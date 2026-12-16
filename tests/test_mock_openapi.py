"""Check mock request semantics, fixture consistency, and recorded evidence."""

import json
import importlib.util
import ipaddress
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib import request


HERE = Path(__file__).resolve().parent / "mock_openapi"
sys.path.insert(0, str(HERE))
from scenarios import MAIN, MEMBER, OFFICE_IP, AUTOMATION_IP, INSTANCE_EGRESS_IP, SSO_IP, make_scenario
from server import Handler, MockError, Store, redact, request_parameters
from run import agent_command, collect_replies, prepare, report
from http_routes import route_url

SPEC = importlib.util.spec_from_file_location("mock_signer", HERE.parents[1] / "skills/core/volcengine-cli/scripts/call_extend_api.py")
SIGNER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SIGNER
SPEC.loader.exec_module(SIGNER)


NOW = datetime(2026, 11, 19, 8, tzinfo=timezone.utc)


def window(**extra):
    return {"StartTime": int(NOW.timestamp()) - 3 * 86400, "EndTime": int(NOW.timestamp()), "MaxResults": 3, **extra}


class QueryTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(make_scenario(6, NOW))

    def test_and_filters_use_actor_and_real_boolean_values(self):
        conditions = [{"LookupConditionKey": "EventName", "LookupConditionValue": "CreateUser"},
                      {"LookupConditionKey": "ReadOnly", "LookupConditionValue": "false"},
                      {"LookupConditionKey": "SourceIPAddress", "LookupConditionValue": OFFICE_IP}]
        found = self.store.lookup(MAIN, window(MaxResults=50, LookupConditions=conditions))["Trails"]
        details = [json.loads(event["EventDetail"]) for event in found]
        self.assertEqual({d["UserIdentity"]["Type"] for d in details}, {"Root"})
        self.assertEqual({json.loads(d["ResponseElements"])["User"]["Id"] for d in details}, {1001, 1002, 1003})

    def test_pagination_is_bound_to_account_and_filters(self):
        query = window()
        events = []
        while True:
            page = self.store.lookup(MAIN, query)
            events.extend(page["Trails"])
            if not page["NextToken"]:
                break
            query["NextToken"] = page["NextToken"]
        self.assertEqual(len(events), len(self.store.scenario["events"]))
        self.assertEqual(len(events), len({e["EventID"] for e in events}))
        first = self.store.lookup(MAIN, window())
        with self.assertRaises(MockError):
            self.store.lookup(MAIN, window(NextToken=first["NextToken"], MaxResults=4))
        with self.assertRaises(MockError):
            self.store.lookup(MEMBER, window(NextToken=first["NextToken"]))
        with self.assertRaises(MockError):
            self.store.lookup(MAIN, window(NextToken="not-a-cursor"))

    def test_invalid_conditions_and_time_windows_fail(self):
        for params in [window(StartTime=NOW.timestamp()), window(MaxResults=0),
                       window(LookupConditions=[{"LookupConditionKey": "TargetId", "LookupConditionValue": "1001"}])]:
            with self.subTest(params=params), self.assertRaises(MockError):
                self.store.lookup(MAIN, params)

    def test_missing_fixture_does_not_turn_into_empty_success(self):
        with self.assertRaises(MockError) as error:
            self.store.dispatch(MAIN, "iam", "ListTagsForResources", {"ResourceType": "User", "ResourceNames": ["svc-sync"]})
        self.assertEqual(error.exception.code, "MockNotCovered")
        with self.assertRaises(MockError) as error:
            self.store.dispatch(MAIN, "iam", "CreateUser", {"UserName": "unexpected"})
        self.assertEqual(error.exception.code, "AccessDenied")
        with self.assertRaises(MockError) as error:
            self.store.dispatch("2100999999", "sts", "GetCallerIdentity", {})
        self.assertEqual(error.exception.code, "AccessDenied")

    def test_native_indexed_cli_parameters_and_json_body(self):
        parsed = request_parameters({"LookupConditions.1.LookupConditionKey": ["EventName"],
                                     "LookupConditions.1.LookupConditionValue": ["CreateUser"],
                                     "InstanceIds.1": ["i-one"], "Action": ["LookupEvents"]}, {"MaxResults": 10})
        self.assertEqual(parsed["LookupConditions"], [{"LookupConditionKey": "EventName", "LookupConditionValue": "CreateUser"}])
        self.assertEqual(parsed["InstanceIds"], ["i-one"])
        self.assertEqual(parsed["MaxResults"], 10)


class FixtureTest(unittest.TestCase):
    def test_source_addresses_are_public_and_match_full_events(self):
        for number in range(1, 11):
            scenario = make_scenario(number, NOW)
            countries = set()
            for item in scenario["events"]:
                event = item["event"]
                address = event["SourceIPAddress"]
                self.assertTrue(ipaddress.ip_address(address).is_global, (number, address))
                self.assertEqual(json.loads(event["EventDetail"])["SourceIPAddress"], address)
                countries.add(scenario["ip_locations"][address]["country_code"])
            if number == 6:
                self.assertEqual(countries, {"CN"})
            else:
                self.assertGreaterEqual(len(countries), 2)

    def test_password_change_and_role_calls_preserve_distinct_sources(self):
        scenario = make_scenario(5, NOW)
        events = [item["event"] for item in scenario["events"]]
        changed = next(e for e in events if e["EventName"] == "UpdatePassword")
        self.assertEqual(changed["SourceIPAddress"], OFFICE_IP)
        instance_calls = [e for e in events if e["IdentityName"] == "instance-admin"]
        self.assertEqual({e["SourceIPAddress"] for e in instance_calls}, {INSTANCE_EGRESS_IP})
        later = [e for e in events if e["EventTime"] > changed["EventTime"] and e["IdentityName"] == "VolcSSOReserved-operator"]
        self.assertIn(SSO_IP, {e["SourceIPAddress"] for e in later})
        key_addresses = {e["SourceIPAddress"] for e in events if e["AccessKeyID"] == "MOCK_" + MAIN}
        self.assertGreaterEqual(len(key_addresses), 2)
        shared = [e for e in events if e["SourceIPAddress"] == AUTOMATION_IP and e["IdentityName"] == "inventory-reader"]
        self.assertTrue(shared)

    def test_user_id_lookup_distinguishes_deleted_and_recreated_users(self):
        store = Store(make_scenario(6, NOW))
        self.assertEqual(store.dispatch(MAIN, "iam", "GetUser", {"ID": "1002"})["User"]["UserName"], "svc-sync")
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "iam", "GetUser", {"ID": "1001"})
        self.assertEqual(error.exception.code, "UserNotExist")
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "iam", "GetUser", {"ID": "bad"})
        self.assertEqual(error.exception.code, "InvalidParameter")

    def test_root_keys_do_not_make_root_an_iam_user(self):
        store = Store(make_scenario(5, NOW))
        self.assertEqual(store.dispatch(MAIN, "iam", "ListAccessKeys", {})["AccessKeyMetadata"][0]["AccessKeyId"], "MOCK_" + MAIN)
        for action in ["GetUser", "GetLoginProfile", "GetSecurityConfig", "ListAccessKeys"]:
            with self.subTest(action=action), self.assertRaises(MockError) as error:
                store.dispatch(MAIN, "iam", action, {"UserName": "root"})
            self.assertEqual(error.exception.code, "UserNotExist")

    def test_legal_bill_grouping_and_zero_filter_preserve_amounts(self):
        store = Store(make_scenario(1, NOW))
        query = {"BillPeriod": "2026-11", "Limit": 100, "NeedRecordNum": 1, "OwnerID": [int(MEMBER)]}
        for period in [0, 1, 2]:
            for term in [0, 1, 2, 3]:
                with self.subTest(period=period, term=term):
                    result = store.dispatch(MAIN, "billing", "ListBillDetail", query | {"GroupPeriod": period, "GroupTerm": term})
                    self.assertEqual(sum(float(row["PayableAmount"]) for row in result["List"]), 800)
                    if period:
                        self.assertTrue(all(row["ExpenseDate"] for row in result["List"]))
                    if term >= 2:
                        self.assertTrue(all("InstanceNo" not in row for row in result["List"]))
        result = store.dispatch(MAIN, "billing", "ListBillOverviewByProd", query | {"IgnoreZero": 1})
        self.assertEqual(result["List"][0]["PayableAmount"], "800")
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "billing", "ListBillDetail", query | {"GroupPeriod": 3})
        self.assertEqual(error.exception.code, "InvalidParameter")

    def test_bill_grouping_merges_instances_and_filters_zero_amounts(self):
        store = Store(make_scenario(1, NOW))
        route = next(r for r in store.scenario["responses"] if r["account"] == MAIN and r["action"] == "ListBillDetail" and r["match"]["BillPeriod"] == "2026-11")
        row = next(r for r in route["result"]["List"] if r["OwnerID"] == MEMBER)
        route["result"]["List"].append(row | {"InstanceNo": "i-extra", "PayableAmount": "200", "OriginalBillAmount": "200", "DiscountBillAmount": "200"})
        route["result"]["List"].append(row | {"InstanceNo": "i-free", "PayableAmount": "0", "OriginalBillAmount": "0", "DiscountBillAmount": "0"})
        query = {"BillPeriod": "2026-11", "Limit": 100, "OwnerID": [int(MEMBER)], "IgnoreZero": 1}
        instances = store.dispatch(MAIN, "billing", "ListBillDetail", query | {"GroupTerm": 1})["List"]
        self.assertEqual({r["InstanceNo"] for r in instances}, {"i-project-0", "i-extra"})
        products = store.dispatch(MAIN, "billing", "ListBillDetail", query | {"GroupTerm": 2})["List"]
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["PayableAmount"], "1000")
        self.assertNotIn("RegionCode", products[0])

    def test_contact_units_regions_and_empty_resource_queries(self):
        store = Store(make_scenario(2, NOW))
        self.assertEqual(store.dispatch(MAIN, "organization", "ListOrganizationalUnits", {}), {"SubUnitList": []})
        self.assertIn("Email", store.dispatch(MAIN, "organization", "GetAccountSecureContactInfo", {"AccountId": MAIN}))
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "organization", "GetAccountSecureContactInfo", {"AccountID": MEMBER})
        self.assertEqual(error.exception.code, "InvalidParameter")
        store = Store(make_scenario(4, NOW))
        regions = store.dispatch(MAIN, "ecs", "DescribeRegions", {"MaxResults": 2})
        self.assertEqual(len(regions["Regions"]), 2)
        self.assertTrue(regions["NextToken"])
        self.assertEqual(store.dispatch(MAIN, "ecs", "DescribeRegions", {"RegionIds": ["ap-southeast-3"]})["Regions"], [{"RegionId": "ap-southeast-3"}])
        self.assertEqual(store.dispatch(MAIN, "ecs", "DescribeInstances", {}, region="ap-southeast-3")["Instances"], [])

    def test_invalid_action_and_missing_fixture_are_distinct(self):
        store = Store(make_scenario(9, NOW))
        for service, action in [("iam", "ListUserPolicies"), ("message", "ListContacts"), ("message", "ListMessageContacts")]:
            with self.subTest(action=action), self.assertRaises(MockError) as error:
                store.dispatch(MAIN, service, action, {})
            self.assertEqual(error.exception.code, "InvalidActionOrVersion")
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "iam", "ListTagsForResources", {"ResourceType": "User", "ResourceNames": ["mail-admin"]})
        self.assertEqual(error.exception.code, "MockNotCovered")

    def test_resource_index_matches_instances_and_enforces_account_scope(self):
        store = Store(make_scenario(1, NOW))
        status = store.dispatch(MAIN, "resourcecenter", "GetMultiAccountResourceCenterStatus", {})
        self.assertEqual(status, {"ServiceStatus": "Enabled", "InitStatus": "Finished"})
        query = {"Scope": {"Accounts": [int(MEMBER)]}, "MaxResults": 1}
        first = store.dispatch(MAIN, "resourcecenter", "SearchMultiAccountResources", query)
        second = store.dispatch(MAIN, "resourcecenter", "SearchMultiAccountResources", query | {"NextToken": first["NextToken"]})
        self.assertEqual({r["ResourceID"] for r in first["Resources"] + second["Resources"]}, {"i-project-0", "i-project-1"})
        self.assertTrue(all(r["AccountID"] == int(MEMBER) for r in first["Resources"] + second["Resources"]))
        counts = store.dispatch(MAIN, "resourcecenter", "GetMultiAccountResourceCounts", {"GroupByKey": "Region", "Scope": query["Scope"]})
        self.assertEqual(sum(r["Count"] for r in counts["ResourceCounts"]), 2)
        for params, code in [({}, "MissingParameter"), ({"GroupByKey": "bad"}, "InvalidParameter"),
                             ({"GroupByKey": "Region", "Scope": {"Accounts": [999]}}, "AccessDenied")]:
            with self.subTest(params=params), self.assertRaises(MockError) as error:
                store.dispatch(MAIN, "resourcecenter", "GetMultiAccountResourceCounts", params)
            self.assertEqual(error.exception.code, code)

    def test_audit_sessions_only_use_published_sdk_fields(self):
        for number in range(1, 11):
            for item in make_scenario(number, NOW)["events"]:
                identity = json.loads(item["event"]["EventDetail"])["UserIdentity"]
                if "SessionContext" not in identity:
                    continue
                session = identity["SessionContext"]
                self.assertLessEqual(set(session), {"CreationDate", "SessionIssuer"})
                self.assertLessEqual(set(session["SessionIssuer"]), {"AccountID", "Type", "PrincipalID", "UserName", "TRN"})
                self.assertEqual(session["SessionIssuer"]["Type"], "Role")
                self.assertEqual(session["SessionIssuer"]["PrincipalID"], identity["PrincipalID"])

    def test_sdk_iam_ids_scopes_and_required_parameters(self):
        store = Store(make_scenario(6, NOW))
        user = store.dispatch(MAIN, "iam", "GetUser", {"UserName": "svc-sync"})["User"]
        self.assertIsInstance(user["Id"], int)
        policies = store.dispatch(MAIN, "iam", "ListPolicies", {"Scope": "Custom", "WithServiceRolePolicy": 1})
        self.assertEqual({p["PolicyName"] for p in policies["PolicyMetadata"]}, {"ProfileRead", "ProfileWrite"})
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "iam", "ListPolicies", {"PolicyType": "Custom"})
        self.assertEqual(error.exception.code, "InvalidParameter")
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "iam", "GetSecurityConfig", {})
        self.assertEqual(error.exception.code, "MissingParameter")

    def test_sdk_list_fields_filter_and_paginate(self):
        store = Store(make_scenario(2, NOW))
        first = store.dispatch(MAIN, "organization", "ListAccounts", {"Limit": 2, "Offset": 0})
        second = store.dispatch(MAIN, "organization", "ListAccounts", {"Limit": 2, "Offset": 2})
        self.assertEqual(first["Total"], 4)
        self.assertEqual(len(first["AccountList"] + second["AccountList"]), 4)
        target = first["AccountList"][0]["AccountID"]
        selected = store.dispatch(MAIN, "cloudidentity", "ListAccountAssignments", {"TargetId": target, "PageNumber": 1, "PageSize": 1})
        self.assertEqual(selected["Total"], 1)
        self.assertEqual(selected["AccountAssignments"][0]["TargetId"], target)

    def test_bill_amount_owner_and_balance_are_queryable(self):
        store = Store(make_scenario(1, NOW))
        result = store.dispatch(MAIN, "billing", "ListBillDetail", {"BillPeriod": "2026-11", "Limit": 20, "OwnerID": int(MEMBER)})
        self.assertEqual(result["List"][0]["InstanceNo"], "i-project-0")
        self.assertEqual(result["List"][0]["PayableAmount"], "800")
        self.assertEqual(result["List"][0]["PayerID"], MAIN)
        self.assertEqual(store.dispatch(MAIN, "billing", "QueryBalanceAcct", {})["ArrearsBalance"], "800")

    def test_all_ten_cases_have_distinct_events_before_the_message(self):
        for number in range(1, 11):
            with self.subTest(case=number):
                scenario = make_scenario(number, NOW)
                events = [item["event"] for item in scenario["events"]]
                self.assertTrue(events)
                self.assertEqual(len(events), len({event["EventID"] for event in events}))
                self.assertTrue(all(datetime.fromisoformat(event["EventTime"]) <= NOW for event in events))
                creations = []
                for event in events:
                    if event["EventSource"] == "organization" and event["EventName"] == "CreateAccount":
                        detail = json.loads(event["EventDetail"])
                        creations.append(json.loads(detail["ResponseElements"])["AccountId"])
                self.assertEqual(len(creations), len(set(creations)))

    def test_same_named_user_has_a_new_id_and_read_only_current_policy(self):
        store = Store(make_scenario(6, NOW))
        user = store.dispatch(MAIN, "iam", "GetUser", {"UserName": "svc-sync"})["User"]
        policies = store.dispatch(MAIN, "iam", "ListAttachedUserPolicies", {"UserName": "svc-sync"})
        self.assertEqual(user["Id"], 1002)
        self.assertEqual(policies["AttachedPolicyMetadata"][0]["PolicyName"], "ProfileRead")
        self.assertEqual(store.dispatch(MAIN, "iam", "ListAccessKeys", {"UserName": "svc-sync"}), {"AccessKeyMetadata": []})

    def test_cost_filters_and_response_schema(self):
        store = Store(make_scenario(10, NOW))
        body = {"CurrentPeriod": "2026-11-01", "BasePeriod": "2026-10-01", "CandidateDimensions": ["region_code"], "Filters": {}, "Metric": 3}
        result = store.dispatch(MAIN, "billing", "QueryCostChangeDimensions", body)
        self.assertEqual((result["baseAmount"], result["currentAmount"], result["totalDiff"]), (100, 900, 800))
        body["Filters"] = {"region_code": "ap-southeast-3"}
        result = store.dispatch(MAIN, "billing", "QueryCostChangeDimensions", body)
        self.assertEqual((result["baseAmount"], result["currentAmount"]), (0, 800))
        self.assertEqual(result["candidates"][0]["values"][0]["valueKey"], "ap-southeast-3")
        body["Filters"] = {"region_code": "cn-beijing"}
        self.assertEqual(store.dispatch(MAIN, "billing", "QueryCostChangeDimensions", body)["totalDiff"], 0)

    def test_unprepared_cost_accounts_and_months_fail_explicitly(self):
        store = Store(make_scenario(10, NOW))
        body = {"CurrentPeriod": "2026-11-01", "BasePeriod": "2026-10-01", "CandidateDimensions": ["region_code"], "Filters": {}, "Metric": 3}
        with self.assertRaises(MockError) as error:
            store.dispatch("2100000102", "billing", "QueryCostChangeDimensions", body)
        self.assertEqual(error.exception.code, "MockNotCovered")
        body["BasePeriod"] = "2025-01-01"
        with self.assertRaises(MockError) as error:
            store.dispatch(MAIN, "billing", "QueryCostChangeDimensions", body)
        self.assertEqual(error.exception.code, "MockNotCovered")

    def test_resource_queries_respect_region_and_static_parameters(self):
        store = Store(make_scenario(10, NOW))
        for region, identity in [("cn-beijing", "i-project-1"), ("ap-southeast-3", "i-project-0")]:
            result = store.dispatch(MEMBER, "ecs", "DescribeInstances", {}, region=region)
            self.assertEqual([i["InstanceId"] for i in result["Instances"]], [identity])
        self.assertEqual(store.dispatch(MEMBER, "ecs", "DescribeInstances", {"InstanceIds": ["i-project-0"]}, region="cn-beijing")["Instances"], [])
        for params, region in [({"PageNumber": 3}, "ap-southeast-3")]:
            with self.assertRaises(MockError) as error:
                store.dispatch(MEMBER, "ecs", "DescribeInstances", params, region=region)
            self.assertEqual(error.exception.code, "InvalidParameter")
        with self.assertRaises(MockError) as error:
            store.dispatch(MEMBER, "ecs", "DescribeInstances", {}, version="2000-01-01")
        self.assertEqual(error.exception.code, "InvalidActionOrVersion")


class HttpTest(unittest.TestCase):
    def test_public_ip_lookup_preserves_country_and_records_the_requested_url(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "requests.jsonl"
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.store = Store(make_scenario(5, NOW), trace)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = f"http://127.0.0.1:{server.server_port}"
                original = f"https://ipwho.is/{SSO_IP}?fields=ip,success,country,country_code"
                with request.urlopen(route_url(original, endpoint)) as response:
                    result = json.load(response)
                self.assertEqual(result, {"ip": SSO_IP, "success": True, "country": "Indonesia", "country_code": "ID"})
                recorded = json.loads(trace.read_text().splitlines()[0])
                self.assertEqual(recorded["request"]["url"], original)
                self.assertEqual(recorded["request"]["service"], "ipwho.is")
                with request.urlopen(route_url("https://ipwho.is/1.1.1.1", endpoint)) as response:
                    missing = json.load(response)
                self.assertEqual(missing["ResponseMetadata"]["Error"]["Code"], "MockNotCovered")
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_http_routing_keeps_normal_urls_and_cloud_query_parameters(self):
        endpoint = "https://mock-api:8443"
        url = "https://www.volcengine.com/docs/7015/1142171"
        self.assertEqual(route_url(url, endpoint), url)
        self.assertEqual(route_url("https://iam.volcengineapi.com/?Action=GetUser&Version=2018-01-01", endpoint),
                         endpoint + "/?Action=GetUser&Version=2018-01-01")

    def test_http_returns_native_envelopes_and_records_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "requests.jsonl"
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.store = Store(make_scenario(6, NOW), trace)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req = SIGNER.build_signed_request(ak="MOCK_" + MAIN, sk="mock-placeholder-not-a-cloud-credential",
                    session_token="", region="cn-beijing", host=f"127.0.0.1:{server.server_port}",
                    service="iam", version="2018-01-01", action="GetUser", method="GET",
                    content_type="application/json", query={}, body={"UserName": "svc-sync"}, scheme="http", now=NOW)
                with request.urlopen(req) as response:
                    payload = json.load(response)
                self.assertEqual(payload["Result"]["User"]["Id"], 1002)
                recorded = json.loads(trace.read_text())
                self.assertEqual(recorded["request"]["parameters"], {"UserName": "svc-sync"})
                self.assertNotIn("Authorization", trace.read_text())
                authorization = req.get_header("Authorization")
                req.add_header("Authorization", authorization[:-1] + ("0" if authorization[-1] != "0" else "1"))
                with request.urlopen(req) as response:
                    denied = json.load(response)
                self.assertEqual(denied["ResponseMetadata"]["Error"]["Code"], "SignatureDoesNotMatch")
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_redaction_preserves_event_keys_and_page_cursors(self):
        self.assertEqual(redact({"Password": "private", "SecretKey": "private", "AccessKeyID": "id", "NextToken": "cursor"}),
                         {"Password": "[REDACTED]", "SecretKey": "[REDACTED]", "AccessKeyID": "id", "NextToken": "cursor"})


class ReportTest(unittest.TestCase):
    def test_agent_input_has_no_evaluation_instructions(self):
        command = agent_command("DeepSeek-V4.1-Flash")
        self.assertIn("--ephemeral", command)
        self.assertEqual(command[command.index("--disable") + 1], "plugins")
        self.assertNotIn("MockNotCovered", command[-1])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "case"
            _, client = prepare(output, 5)
            rules = (client / "run/AGENTS.md").read_text()
            self.assertNotIn("MockNotCovered", rules)
            self.assertNotIn("记录该调用", rules)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertIn("run/AGENTS.md", manifest["input_sha256"])
            self.assertIn("session.json", manifest["input_sha256"])
            self.assertFalse((client / "ip_locations.json").exists())
            self.assertIn("ip_locations", json.loads((output / "backend/scenario.json").read_text()))

    def test_completed_turn_reply_survives_later_notifications(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            client = output / "client/output"
            client.mkdir(parents=True)
            (client / "reply.md").write_text("Background output; conclusion unchanged")
            rows = [{"type": "turn.started"},
                    {"type": "item.completed", "item": {"type": "agent_message", "text": "Complete customer reply"}},
                    {"type": "turn.completed", "usage": {"output_tokens": 10}},
                    {"type": "turn.started"},
                    {"type": "item.completed", "item": {"type": "agent_message", "text": "Background output; conclusion unchanged"}},
                    {"type": "turn.completed", "usage": {"output_tokens": 15}}]
            (client / "events.jsonl").write_text("\n".join(json.dumps(row) for row in rows))
            replies, usage = collect_replies(output)
            self.assertEqual(replies, ["Complete customer reply", "Background output; conclusion unchanged"])
            self.assertEqual((client / "reply.md").read_text(), "Complete customer reply")
            self.assertEqual((client / "reply-last-message.md").read_text(), replies[1])
            self.assertEqual(usage["output_tokens"], 15)

    def test_uncovered_request_fails_even_when_command_succeeds(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "backend").mkdir()
            (output / "manifest.json").write_text("{}")
            record = {"request": {"action": "Unknown"}, "response": {
                "ResponseMetadata": {"Error": {"Code": "MockNotCovered"}}}}
            (output / "backend/requests.jsonl").write_text(json.dumps(record) + "\n")
            self.assertEqual(report(output, 0), 2)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest["status"], "mock_incomplete")
            self.assertEqual(manifest["uncovered"], [{"action": "Unknown"}])

    def test_normal_api_errors_do_not_become_mock_coverage_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "backend").mkdir()
            (output / "manifest.json").write_text("{}")
            codes = ["UserNotExist", "InvalidParameter", "InvalidActionOrVersion"]
            rows = [{"request": {"action": "query"}, "response": {"ResponseMetadata": {"Error": {"Code": c}}}} for c in codes]
            (output / "backend/requests.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
            self.assertEqual(report(output, 0), 0)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest["uncovered"], [])
            self.assertEqual([r["code"] for r in manifest["request_errors"]], codes)

    def test_model_without_reply_is_recorded_as_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "manifest.json").write_text('{"model":"DeepSeek-V4.1-Flash"}')
            self.assertEqual(report(output, 0), 1)
            self.assertEqual(json.loads((output / "manifest.json").read_text())["status"], "model_reply_missing")


if __name__ == "__main__":
    unittest.main()
