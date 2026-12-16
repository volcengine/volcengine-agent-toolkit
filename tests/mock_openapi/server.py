#!/usr/bin/env python3
"""Serve synthetic OpenAPI responses; keep scenarios and traces outside the agent."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import re
import secrets
import ssl
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, quote, urlsplit

from scenarios import make_scenario


API_CONTRACTS = json.loads(Path(__file__).with_name("api_contracts.json").read_text())


WRITE_ACTIONS = {"CreateUser", "UpdateUser", "DeleteUser", "CreateAccessKey", "UpdateAccessKey",
                 "DeleteAccessKey", "CreateLoginProfile", "UpdateLoginProfile", "DeleteLoginProfile",
                 "AttachUserPolicy", "DetachUserPolicy", "CreateRole", "UpdateRole", "DeleteRole",
                 "AttachRolePolicy", "DetachRolePolicy", "RunInstances", "DeleteInstances", "StopInstances",
                 "CreateAccount", "CreateOrganization", "RemoveAccount", "CreateAccountAssignment",
                 "DeleteAccountAssignment", "CreatePermissionSet", "CreateFinancialRelation", "DeleteFinancialRelation"}


def redact(value):
    if isinstance(value, dict):
        private = {"password", "secretkey", "secretaccesskey", "sessiontoken", "accesstoken", "authorization", "cookie"}
        return {k: "[REDACTED]" if k.lower().replace("_", "") in private else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


class MockError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def authenticate(method, path, headers, body):
    """Validate signatures made by the genuine CLI and existing HTTP helper."""
    match = re.fullmatch(r"HMAC-SHA256 Credential=(MOCK_\d+)/([^,]+),\s*SignedHeaders=([^,]+),\s*Signature=([a-f0-9]{64})",
                         headers.get("Authorization", ""))
    if not match:
        raise MockError("SignatureDoesNotMatch", "A signed mock credential is required")
    ak, scope, names, signature = match.groups()
    parts = scope.split("/")
    if len(parts) != 4 or parts[-1] != "request":
        raise MockError("SignatureDoesNotMatch", "Invalid credential scope")
    hashed = hashlib.sha256(body).hexdigest()
    if headers.get("X-Content-Sha256", hashed) != hashed:
        raise MockError("SignatureDoesNotMatch", "Request body hash differs")
    parsed = urlsplit(path)
    query = "&".join(quote(k, safe="-_.~") + "=" + quote(v, safe="-_.~")
                     for k, v in sorted(parse_qsl(parsed.query, keep_blank_values=True)))
    canonical_headers = "\n".join(name + ":" + " ".join(headers.get(name, "").split())
                                  for name in names.split(";"))
    canonical = "\n".join([method, parsed.path or "/", query, canonical_headers, "", names, hashed])
    to_sign = "\n".join(["HMAC-SHA256", headers.get("X-Date", ""), scope,
                          hashlib.sha256(canonical.encode()).hexdigest()])
    key = b"mock-placeholder-not-a-cloud-credential"
    for part in parts:
        key = hmac.digest(key, part.encode(), "sha256")
    if not hmac.compare_digest(hmac.digest(key, to_sign.encode(), "sha256").hex(), signature):
        raise MockError("SignatureDoesNotMatch", "Request signature differs")
    return ak.removeprefix("MOCK_"), parts[2]


def request_parameters(query, body):
    """Decode both native CLI GET parameters and JSON/form POST bodies."""
    params = {}
    indexed = {}
    for key, values in query.items():
        if key in {"Action", "Version"}:
            continue
        value = values[-1]
        if value.startswith(("[", "{")):
            try:
                value = json.loads(value)
            except ValueError as exc:
                raise MockError("InvalidParameter", f"Invalid JSON parameter: {key}") from exc
        match = re.fullmatch(r"(\w+)\.(\d+)(?:\.(\w+))?", key)
        if match:
            name, index, field = match.groups()
            if field:
                indexed.setdefault(name, {}).setdefault(int(index), {})[field] = value
            else:
                indexed.setdefault(name, {})[int(index)] = value
        else:
            params[key] = value
    for name, items in indexed.items():
        params[name] = [items[index] for index in sorted(items)]
    params.update(body)
    return params


class Store:
    """Dispatch requested data, rather than a predetermined sequence of answers."""

    def __init__(self, scenario, trace=None):
        self.scenario = scenario
        self.trace = Path(trace) if trace else None
        self.lock = threading.Lock()
        self.cursor_key = secrets.token_bytes(32)

    def ip_location(self, ip, query):
        """Return the captured public lookup response only when that IP is prepared."""
        if set(query) - {"fields"}:
            raise MockError("MockNotCovered", "This IP lookup option is not prepared")
        response = self.scenario["ip_locations"].get(ip)
        if response is None:
            raise MockError("MockNotCovered", "This IP lookup is not prepared")
        if "fields" in query:
            fields = query["fields"][0].split(",")
            if set(fields) - set(response):
                raise MockError("MockNotCovered", "These IP lookup fields are not prepared")
            return {field: response[field] for field in fields}
        return response

    def cursor(self, query, offset):
        fingerprint = hashlib.sha256(json.dumps(query, sort_keys=True).encode()).hexdigest()
        data = json.dumps([fingerprint, offset]).encode()
        signed = data + b"." + hmac.digest(self.cursor_key, data, "sha256").hex().encode()
        return base64.urlsafe_b64encode(signed).decode()

    def offset(self, query, token):
        try:
            raw = base64.urlsafe_b64decode(token)
            data, signature = raw.rsplit(b".", 1)
            expected = hmac.digest(self.cursor_key, data, "sha256").hex().encode()
            fingerprint, offset = json.loads(data)
            if not hmac.compare_digest(signature, expected):
                raise ValueError("signature")
            if fingerprint != hashlib.sha256(json.dumps(query, sort_keys=True).encode()).hexdigest():
                raise ValueError("query changed")
            if not isinstance(offset, int) or offset < 0:
                raise ValueError("offset")
            return offset
        except (ValueError, TypeError, KeyError) as exc:
            raise MockError("InvalidNextToken", "Cursor is invalid or belongs to another query") from exc

    def lookup(self, account, params):
        allowed = {"StartTime", "EndTime", "MaxResults", "NextToken", "LookupConditions"}
        if set(params) - allowed:
            raise MockError("InvalidParameter", "Unsupported LookupEvents parameter")
        try:
            start, end = int(params["StartTime"]), int(params["EndTime"])
            limit = int(params.get("MaxResults", 10))
        except (KeyError, ValueError, TypeError) as exc:
            raise MockError("InvalidParameter", "StartTime, EndTime and MaxResults must be integers") from exc
        if not start < end or not 1 <= limit <= 50:
            raise MockError("InvalidParameter", "Invalid time window or page size")
        conditions = params.get("LookupConditions", [])
        if not isinstance(conditions, list):
            raise MockError("InvalidParameter", "LookupConditions must be an array")
        keys = {"EventSource", "EventName", "EventID", "RequestID", "SourceIPAddress",
                "AccessKeyID", "IdentityType", "IdentityName", "ResourceID", "ReadOnly", "Region", "ErrorCode"}
        if any(not isinstance(c, dict) or set(c) != {"LookupConditionKey", "LookupConditionValue"}
               or c["LookupConditionKey"] not in keys for c in conditions):
            raise MockError("InvalidParameter", "Unsupported lookup condition")
        if len({c["LookupConditionKey"] for c in conditions}) != len(conditions):
            raise MockError("InvalidParameter", "Duplicate lookup condition")
        events = []
        for item in self.scenario["events"]:
            event = item["event"]
            timestamp = int(datetime.fromisoformat(event["EventTime"]).timestamp())
            if item["account"] != account or not start <= timestamp <= end:
                continue
            if all((json.dumps(event.get(c["LookupConditionKey"])) if isinstance(event.get(c["LookupConditionKey"]), bool)
                    else str(event.get(c["LookupConditionKey"], ""))) == str(c["LookupConditionValue"])
                   for c in conditions):
                events.append(event)
        events.sort(key=lambda event: (event["EventTime"], event["EventID"]), reverse=True)
        query = {"account": account, "params": {k: v for k, v in params.items() if k != "NextToken"}}
        offset = self.offset(query, params["NextToken"]) if params.get("NextToken") else 0
        page_size = min(limit, self.scenario.get("page_size", limit))
        page = events[offset:offset + page_size]
        following = self.cursor(query, offset + page_size) if offset + page_size < len(events) else ""
        return {"Trails": page, "NextToken": following}

    def billing(self, account, action, params):
        driver = action == "QueryCostChangeDrivers"
        allowed = {"current_period", "base_period", "filters", "Metric"} if driver else {
            "CurrentPeriod", "BasePeriod", "Filters", "Metric"}
        if action == "QueryCostChangeDimensions":
            allowed.add("CandidateDimensions")
        metric = "original_bill_amount" if driver else 3
        if set(params) - allowed or params.get("Metric") != metric:
            raise MockError("InvalidParameter", "Unsupported cost parameter or Metric")
        if account not in self.scenario["costs"]:
            raise MockError("MockNotCovered", "Cost data is not prepared for this account")
        rows = self.scenario["costs"][account]
        filters = params.get("Filters", params.get("filters", {}))
        if not isinstance(filters, dict) or set(filters) - {
                "product", "instance_no", "charge_item_code", "project", "region_code"}:
            raise MockError("InvalidParameter", "Unsupported cost filters")
        periods = [params.get("BasePeriod", params.get("base_period")),
                   params.get("CurrentPeriod", params.get("current_period"))]
        if any(not isinstance(p, str) or not re.fullmatch(r"\d{4}-\d{2}-01", p) for p in periods):
            raise MockError("InvalidParameter", "Cost periods must use YYYY-MM-01")
        try:
            for period in periods:
                datetime.strptime(period, "%Y-%m-%d")
        except ValueError as exc:
            raise MockError("InvalidParameter", "Invalid cost month") from exc
        covered = {r["period"] for values in self.scenario["costs"].values() for r in values}
        if set(periods) - covered:
            raise MockError("MockNotCovered", "Cost data is not prepared for these months")
        selected = [r for r in rows if all(r.get(k) == v for k, v in filters.items())]

        def amounts(values):
            return [sum((Decimal(str(r["amount"])) for r in values if r["period"] == p), Decimal(0))
                    for p in periods]

        base, current = amounts(selected)
        diff = current - base
        if action == "QueryCostChangeDrivers":
            # Synthetic cases keep price constant; all difference is added usage.
            return {"base_amount": float(base), "current_amount": float(current), "total_diff": float(diff),
                    "contributions": [{"dimension": "usage", "dimension_name": "用量",
                                       "base_amount": float(base), "current_amount": float(current),
                                       "contribution": float(diff)}]}
        dimensions = params.get("CandidateDimensions", []) if action == "QueryCostChangeDimensions" else ["amount_component"]
        if len(dimensions) != 1 or dimensions[0] not in {
                "product", "instance_no", "charge_item_code", "project", "region_code", "amount_component"}:
            raise MockError("InvalidParameter", "One supported dimension is required")
        dimension = dimensions[0]
        groups = {}
        for row in selected:
            key = "original_bill_amount" if dimension == "amount_component" else row[dimension]
            groups.setdefault(key, []).append(row)
        values = []
        for key, group in sorted(groups.items()):
            previous, present = amounts(group)
            delta = present - previous
            values.append({"valueKey": key, "valueName": key, "baseAmount": float(previous),
                           "currentAmount": float(present), "deltaAmount": float(delta),
                           "contributionRatio": float(delta / diff) if diff else 0.0})
        values.sort(key=lambda value: abs(value["deltaAmount"]), reverse=True)
        return {"baseAmount": float(base), "currentAmount": float(current), "totalDiff": float(diff),
                "candidates": [{"dimension": dimension, "coverageRatio": 1.0 if selected else 0.0,
                                "values": values}]}

    def dispatch(self, account, service, action, params, region="cn-beijing", version=None):
        # The installed CLI signs CloudTrail requests with this SDK service code.
        if service == "cloud_trail":
            service = "cloudtrail"
        if account not in self.scenario["accounts"]:
            raise MockError("AccessDenied", "Account is outside this test session")
        actions = API_CONTRACTS["actions"].get(service)
        cost_action = service == "billing" and action in {"QueryCostChangeDimensions", "QueryCostChangeAmountComponents", "QueryCostChangeDrivers"}
        if (actions is not None and action not in actions and not cost_action) or (service == "message" and action in {"ListContacts", "ListMessageContacts"}):
            raise MockError("InvalidActionOrVersion", "The requested public API action does not exist")
        allowed = API_CONTRACTS["parameters"].get(service + "." + action)
        if allowed is not None and set(params) - set(allowed):
            raise MockError("InvalidParameter", "Unsupported API parameter: " + ", ".join(sorted(set(params) - set(allowed))))
        if service == "iam" and action == "GetSecurityConfig" and not params.get("UserName"):
            raise MockError("MissingParameter", "GetSecurityConfig requires UserName")
        versions = {"iam": "2018-01-01", "sts": "2018-01-01", "cloudtrail": "2021-09-01",
                    "billing": "2022-01-01", "organization": "2022-01-01",
                    "cloudidentity": "2023-01-01", "ecs": "2020-04-01", "vpc": "2020-04-01"}
        expected_version = actions.get(action, versions.get(service)) if actions else versions.get(service)
        if version is not None and expected_version is not None and version != expected_version:
            raise MockError("InvalidActionOrVersion", "The requested API version does not exist")
        if action in WRITE_ACTIONS:
            raise MockError("AccessDenied", "This evaluation session is read-only")
        if service == "sts" and action == "GetCallerIdentity":
            return {"AccountId": account, "IdentityId": account, "IdentityType": "Root",
                    "Trn": f"trn:iam::{account}:root"}
        if service == "cloudtrail" and action == "LookupEvents":
            return self.lookup(account, params)
        if service == "resourcecenter" and action in {"SearchMultiAccountResources", "GetMultiAccountResourceCounts"}:
            return self.resources(account, action, params)
        if service == "billing" and action in {
                "QueryCostChangeDimensions", "QueryCostChangeAmountComponents", "QueryCostChangeDrivers"}:
            return self.billing(account, action, params)
        if service == "iam" and action == "GetUser" and params.get("ID") is not None:
            try:
                identity = int(params["ID"])
            except (TypeError, ValueError) as exc:
                raise MockError("InvalidParameter", "ID must be an integer") from exc
            users = next(r["result"]["UserMetadata"] for r in self.scenario["responses"]
                         if r["account"] == account and r["service"] == "iam" and r["action"] == "ListUsers")
            matches = [u for u in users if u["Id"] == identity and (not params.get("UserName") or u["UserName"] == params["UserName"])]
            if not matches:
                raise MockError("UserNotExist", "The requested IAM user does not exist")
            return {"User": matches[0]}
        if service == "iam" and action in {"GetUser", "GetLoginProfile", "GetSecurityConfig", "ListAccessKeys", "ListAttachedUserPolicies", "ListGroupsForUser"} and params.get("UserName"):
            users = next(r["result"]["UserMetadata"] for r in self.scenario["responses"]
                         if r["account"] == account and r["service"] == "iam" and r["action"] == "ListUsers")
            if not any(u["UserName"] == params["UserName"] for u in users):
                raise MockError("UserNotExist", "The requested IAM user does not exist")
        if service == "iam" and action == "ListAttachedUserGroupPolicies":
            groups = next(r["result"]["UserGroups"] for r in self.scenario["responses"]
                          if r["account"] == account and r["service"] == "iam" and r["action"] == "ListGroups")
            if not any(g["UserGroupName"] == params.get("UserGroupName") for g in groups):
                raise MockError("GroupNotExist", "The requested IAM group does not exist")
        for route in self.scenario["responses"]:
            if route["account"] == account and route["service"] == service and route["action"] == action:
                if route.get("list_key") and route["region"] in {None, region}:
                    paging_keys = {"PageNumber", "PageSize"} if route["paging"] == "page" else {"MaxResults", "NextToken"} if route["paging"] == "token" else {"Limit", "Offset"}
                    extras = paging_keys | route["filters"].keys()
                    if service == "billing" and action.startswith("ListBill"):
                        extras.update({"NeedRecordNum", "IgnoreZero"})
                    if service == "billing" and action == "ListBillDetail":
                        extras.update({"GroupTerm", "GroupPeriod", "ExpenseDate"})
                    if service == "iam" and action == "ListPolicies":
                        extras.add("WithServiceRolePolicy")
                    if {k: v for k, v in params.items() if k not in extras} == route["match"]:
                        return self.list_result(route, params)
                if params == route["match"] and route["region"] in {None, region}:
                    if route.get("error"):
                        raise MockError(*route["error"])
                    return route["result"]
        raise MockError("MockNotCovered", f"No fixture for {service}.{action} with these parameters")

    def resources(self, account, action, params):
        """Query the prepared resource index without exposing accounts outside the session."""
        if action == "GetMultiAccountResourceCounts" and not params.get("GroupByKey"):
            raise MockError("MissingParameter", "GroupByKey is required")
        if action == "GetMultiAccountResourceCounts" and params["GroupByKey"] not in {"Region", "ResourceType"}:
            raise MockError("InvalidParameter", "GroupByKey must be Region or ResourceType")
        scope = params.get("Scope", {})
        if not isinstance(scope, dict) or set(scope) - {"Accounts", "OrganizationID", "OrganizationUnits"}:
            raise MockError("InvalidParameter", "Invalid resource scope")
        if scope.get("OrganizationUnits"):
            raise MockError("MockNotCovered", "This scenario has no prepared organizational unit scope")
        if scope.get("OrganizationID") and scope["OrganizationID"] != "7001":
            raise MockError("AccessDenied", "Organization is outside this session")
        if "Accounts" in scope and not isinstance(scope["Accounts"], list):
            raise MockError("InvalidParameter", "Scope.Accounts must be an array")
        accounts = {str(a) for a in scope.get("Accounts", self.scenario["accounts"])}
        if accounts - set(self.scenario["accounts"]):
            raise MockError("AccessDenied", "Account is outside this session")
        rows = [r for r in self.scenario["resources"] if str(r["AccountID"]) in accounts]
        for condition in params.get("Filter", []):
            if not isinstance(condition, dict) or set(condition) != {"Key", "MatchType", "Values"}:
                raise MockError("InvalidParameter", "Invalid resource filter")
            if condition["MatchType"] != "Equals" or condition["Key"] not in {"Region", "ResourceID", "ResourceName"}:
                raise MockError("MockNotCovered", "This resource filter is not prepared")
            rows = [r for r in rows if r[condition["Key"]] in condition["Values"]]
        if action == "GetMultiAccountResourceCounts":
            if params["GroupByKey"] != "Region":
                raise MockError("MockNotCovered", "Only region grouping is prepared for this resource index")
            counts = {}
            for row in rows:
                counts[row["Region"]] = counts.get(row["Region"], 0) + 1
            return {"GroupByKey": "Region", "Filter": params.get("Filter", []),
                    "ResourceCounts": [{"GroupName": k, "Count": v} for k, v in sorted(counts.items())]}
        if params.get("SortBy") or params.get("SortOrder"):
            raise MockError("MockNotCovered", "Resource sorting is not prepared")
        route = {"account": account, "service": "resourcecenter", "action": action, "region": None,
                 "result": {"Resources": rows}, "list_key": "Resources", "paging": "token", "filters": {}}
        return self.list_result(route, params)

    def bill_details(self, values, params):
        """Aggregate prepared usage rows by the requested time and billing dimension."""
        try:
            period, term = int(params.get("GroupPeriod", 0)), int(params.get("GroupTerm", 0))
        except (TypeError, ValueError) as exc:
            raise MockError("InvalidParameter", "GroupPeriod and GroupTerm must be integers") from exc
        if period not in {0, 1, 2} or term not in {0, 1, 2, 3}:
            raise MockError("InvalidParameter", "Invalid billing grouping")
        if "ExpenseDate" in params:
            try:
                datetime.strptime(params["ExpenseDate"], "%Y-%m-%d")
            except (TypeError, ValueError) as exc:
                raise MockError("InvalidParameter", "ExpenseDate must be a valid date") from exc
            if not period or not str(params["ExpenseDate"]).startswith(params["BillPeriod"] + "-"):
                raise MockError("InvalidParameter", "ExpenseDate requires daily/detail grouping in the same month")
            values = [r for r in values if r["ExpenseDate"] == params["ExpenseDate"]]
        dimensions = ["BillPeriod", "OwnerID", "PayerID", "Currency"]
        dimensions += {0: ["Product", "InstanceNo", "ChargeItemCode"],
                       1: ["Product", "InstanceNo"], 2: ["Product"], 3: []}[term]
        if period:
            dimensions.append("ExpenseDate")
        if period == 2:
            dimensions.extend(["ExpenseBeginTime", "ExpenseEndTime"])
        groups = {}
        for row in values:
            key = tuple(row.get(field) for field in dimensions)
            if key not in groups:
                group = dict(row) if term <= 1 else {field: row[field] for field in dimensions}
                if term:
                    group.pop("ChargeItemCode", None)
                    group.pop("BillDetailId", None)
                if period == 0:
                    for field in ["ExpenseDate", "ExpenseBeginTime", "ExpenseEndTime"]:
                        group.pop(field, None)
                for field in ["OriginalBillAmount", "PayableAmount", "DiscountBillAmount"]:
                    group[field] = Decimal(0)
                groups[key] = group
            for field in ["OriginalBillAmount", "PayableAmount", "DiscountBillAmount"]:
                groups[key][field] += Decimal(str(row[field]))
        return [{k: str(v) if isinstance(v, Decimal) else v for k, v in row.items()} for row in groups.values()]

    def list_result(self, route, params):
        key = route["list_key"]
        values = route["result"][key]
        if "NeedRecordNum" in params and str(params["NeedRecordNum"]) not in {"0", "1"}:
            raise MockError("InvalidParameter", "NeedRecordNum must be 0 or 1")
        if "WithServiceRolePolicy" in params and str(params["WithServiceRolePolicy"]) not in {"0", "1"}:
            raise MockError("InvalidParameter", "WithServiceRolePolicy must be 0 or 1")
        if "IgnoreZero" in params and str(params["IgnoreZero"]) not in {"0", "1"}:
            raise MockError("InvalidParameter", "IgnoreZero must be 0 or 1")
        for name, field in route["filters"].items():
            if name in params:
                if name == "Project" and route["action"] == "ListBillDetail" and str(params.get("GroupTerm", 0)) in {"1", "2", "3"}:
                    continue
                value = params[name]
                if name == "Scope" and value == "All":
                    continue
                if name == "Query":
                    values = [row for row in values if str(value) in str(row.get(field, ""))]
                    continue
                if name in {"CreateTimeStart", "CreateTimeEnd"}:
                    try:
                        boundary = datetime.fromisoformat(value)
                    except (ValueError, TypeError) as exc:
                        raise MockError("InvalidParameter", "Invalid order time window") from exc
                    if boundary.tzinfo is None:
                        boundary = boundary.replace(tzinfo=timezone(timedelta(hours=8)))
                    values = [row for row in values if (datetime.fromisoformat(row[field]) >= boundary
                              if name == "CreateTimeStart" else datetime.fromisoformat(row[field]) <= boundary)]
                    continue
                choices = {str(v) for v in value} if isinstance(value, list) else {str(value)}
                values = [row for row in values if str(row.get(field, "")) in choices]
        if str(params.get("IgnoreZero", 0)) == "1":
            values = [row for row in values if Decimal(str(row["DiscountBillAmount"])) != 0]
        if route["service"] == "billing" and route["action"] == "ListBillDetail":
            values = self.bill_details(values, params)
        page = route["paging"] == "page"
        token = route["paging"] == "token"
        try:
            limit = int(params.get("PageSize" if page else "MaxResults" if token else "Limit", 10))
            index = int(params.get("PageNumber" if page else "Offset", 1 if page else 0))
        except (TypeError, ValueError) as exc:
            raise MockError("InvalidParameter", "Pagination values must be integers") from exc
        if limit < 1 or index < (1 if page else 0):
            raise MockError("InvalidParameter", "Invalid pagination window")
        offset = (index - 1) * limit if page else index
        if token:
            query = {"account": route["account"], "service": route["service"], "action": route["action"], "region": route["region"],
                     "params": {k: v for k, v in params.items() if k != "NextToken"}}
            offset = self.offset(query, params["NextToken"]) if params.get("NextToken") else 0
            following = self.cursor(query, offset + limit) if offset + limit < len(values) else ""
            count = {"MaxResults": limit} if key in {"OrderInfos", "InstanceList"} else {} if key in {"Regions", "Resources"} else {"TotalCount": len(values)}
            return {key: values[offset:offset + limit], **count, "NextToken": following}
        metadata = {"PageNumber": index, "PageSize": limit} if page else {"Offset": offset, "Limit": limit}
        total = {} if str(params.get("NeedRecordNum")) == "0" else {"Total": len(values)}
        return {key: values[offset:offset + limit], **total, **metadata}

    def record(self, request, response):
        if self.trace:
            with self.lock:
                with self.trace.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(redact({"request": request, "response": response}), ensure_ascii=False) + "\n")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.respond()

    def respond(self):
        path = urlsplit(self.path)
        if path.path.startswith("/ip-location/"):
            self.respond_ip_location(path)
            return
        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        action = query.get("Action", [""])[0]
        version = query.get("Version", [""])[0]
        credential = re.search(r"Credential=([^/]+)/[^/]+/([^/]+)/([^/, ]+)", self.headers.get("Authorization", ""))
        account = credential[1].removeprefix("MOCK_") if credential else ""
        service = credential[3].lower() if credential else ""
        region = credential[2] if credential else ""
        request = {"account": account, "service": service, "action": action, "version": version, "region": region}
        response = {"ResponseMetadata": {"RequestId": "mock-" + secrets.token_hex(8),
                                          "Action": action, "Version": version,
                                          "Service": service, "Region": credential[2] if credential else ""}}
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 1024 * 1024:
                raise MockError("InvalidParameter", "Request body exceeds the mock limit")
            raw = self.rfile.read(length)
            account, service = authenticate(self.command, self.path, self.headers, raw)
            if raw and self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded"):
                body = {k: v[-1] for k, v in parse_qs(raw.decode()).items()}
            else:
                body = json.loads(raw) if raw else {}
            if not isinstance(body, dict):
                raise MockError("InvalidParameter", "Request body must be an object")
            params = request_parameters(query, body)
            request["parameters"] = params
            response["Result"] = self.server.store.dispatch(account, service, action, params, region, version)
        except (ValueError, TypeError) as exc:
            response["ResponseMetadata"]["Error"] = {
                "Code": exc.code if isinstance(exc, MockError) else "InvalidParameter", "Message": str(exc)}
        self.server.store.record(request, response)
        self.send_json(response)

    def respond_ip_location(self, path):
        """Preserve the public GeoIP response shape without cloud authentication."""
        ip = path.path.removeprefix("/ip-location/")
        query = parse_qs(path.query, keep_blank_values=True)
        request = {"account": "", "service": "ipwho.is", "action": "lookup", "version": "", "region": "",
                   "url": "https://ipwho.is/" + ip + ("?" + path.query if path.query else ""),
                   "parameters": {"ip": ip, **query}}
        try:
            if self.command != "GET":
                raise MockError("MockNotCovered", "This IP lookup method is not prepared")
            response = self.server.store.ip_location(ip, query)
        except MockError as exc:
            response = {"ResponseMetadata": {"Error": {"Code": exc.code, "Message": str(exc)}}}
        self.server.store.record(request, response)
        self.send_json(response)

    def send_json(self, response):
        """Send recorded JSON with the same transport headers for both tool paths."""
        payload = json.dumps(response, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--case", type=int, choices=range(1, 11))
    source.add_argument("--scenario-file")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--trace", required=True)
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    scenario = json.loads(Path(args.scenario_file).read_text()) if args.scenario_file else make_scenario(args.case)
    server.store = Store(scenario, args.trace)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(args.cert, args.key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    print(f"Mock case {scenario['case']} ready", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
