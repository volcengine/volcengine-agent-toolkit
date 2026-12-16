"""Synthetic event/configuration fixtures, visible only to the mock backend."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


QUESTIONS = {
    1: "今天突然收到欠费短信，我们最近没开过新资源，怎么回事？",
    2: "组织里怎么多了几个账号？我们没人建过啊。",
    3: "有个不认识的账号，手机号和邮箱都没有，怎么还能买机器，费用还算到我们这边？",
    4: "昨晚收到异地登录提醒，那个 IP 我不认识，是不是有人进了我们账号？",
    5: "密码已经改过了，今天又看到不是我们开的服务，怎么还有人能操作？",
    6: "昨天删掉的子用户 svc-sync 今天又出现了，权限也变了，帮我查一下。",
    7: "控制台里有个 VolcSSOReserved-operator，我们从来没开过云身份中心，这个哪来的？",
    8: "我们有台云服务器突然被退订了，问了一圈没人操作，帮忙看看。",
    9: "收通知的邮箱变成了一个不认识的地址，我们没改过。",
    10: "我们平时只在国内用，最近账单里却出现了海外地域的云服务器费用，帮忙查查怎么来的。",
}
MAIN = "2100000001"
MEMBER = "2100000101"
SECOND = "2100000102"
REGIONS = ["cn-beijing", "cn-shanghai", "cn-guangzhou", "ap-southeast-1", "ap-southeast-3"]
OFFICE_IP = "183.240.245.38"
AUTOMATION_IP = "36.138.2.195"
INSTANCE_EGRESS_IP = "180.184.1.21"
SSO_IP = "103.133.24.50"
MEMBER_IP = "18.140.20.44"
OPERATOR_IP = "202.47.185.158"
ENTRY_IPS = {1: "163.7.5.46", 2: OPERATOR_IP, 3: "103.101.225.25", 4: SSO_IP,
             5: "163.7.5.46", 6: OFFICE_IP, 7: OPERATOR_IP, 8: "163.7.5.46",
             9: "103.101.225.25", 10: MEMBER_IP}
IP_LOOKUPS = json.loads(Path(__file__).with_name("ip_locations.json").read_text())


def policy(actions, resource="*"):
    return json.dumps({"Version": "1", "Statement": [{"Effect": "Allow", "Action": actions, "Resource": [resource]}]})


class Builder:
    def __init__(self, number, now):
        self.number = number
        self.entry_ip = ENTRY_IPS[number]
        self.now = now
        local = now.astimezone(timezone(timedelta(hours=8)))
        self.base = (local.replace(hour=20, minute=0, second=0) - timedelta(days=1)).astimezone(timezone.utc)
        self.today = (now - self.base).total_seconds() / 60 - 10
        self.events = []
        self.responses = []
        self.accounts = [MAIN]
        self.costs = {}
        self.financial_relations = []
        self.actor_keys = {}
        self.sessions = {}

    def route(self, account, service, action, result, *, region=None, list_key=None, paging="offset", filters=None, error=None, **match):
        self.responses.append({"account": account, "service": service, "action": action,
                               "region": region, "match": match, "result": result,
                               "list_key": list_key, "paging": paging, "filters": filters or {}, "error": error})

    def event(self, minute, source, action, *, account=MAIN, kind="Root", name="root",
              identity=None, ip=None, ak=None, request=None, response=None,
              resource="", readonly=False, error="", region="cn-beijing", request_id=None,
              session=None):
        index = len(self.events)
        ip = ip or (INSTANCE_EGRESS_IP if kind == "Service" else self.entry_ip)
        event_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"mock/{self.number}/{index}"))
        time = (self.base + timedelta(minutes=minute)).isoformat(timespec="seconds")
        identity = identity or account
        ak = ak or ("MOCK_" + account if kind == "Root" else self.actor_keys.get((account, name), "MOCK_SESSION_" + identity))
        identity_path = "root" if kind == "Root" else ("role/" if kind in {"AssumedRole", "Service"} else "user/") + name
        actor = {"AccountID": account, "Type": kind, "PrincipalID": identity, "UserName": name,
                 "AccessKeyID": ak, "TRN": f"trn:iam::{account}:{identity_path}"}
        if kind == "Service":
            actor.pop("TRN")
        if kind == "AssumedRole" and session is None:
            session = self.sessions.setdefault((account, identity, ak), {
                "CreationDate": time,
                "SessionIssuer": {"AccountID": account, "Type": "Role", "PrincipalID": identity,
                                  "UserName": name, "TRN": f"trn:iam::{account}:role/{name}"}})
        if session:
            actor["SessionContext"] = session
        detail = {"EventVersion": "v1.1", "EventCategory": "Management", "EventID": event_id,
                  "RequestID": request_id or f"mock-business-{self.number}-{index}", "EventTime": time,
                  "EventType": "ApiCall", "UserIdentity": actor, "EventSource": source,
                  "EventName": action, "Region": region, "SourceIPAddress": ip,
                  "UserAgent": "volcengine-cli/2.0.1", "RequestParameters": json.dumps(request or {}),
                  "ResponseElements": json.dumps(response or {}), "ErrorCode": error,
                  "ReadOnly": readonly}
        self.events.append({"account": account, "event": {
            "EventID": event_id, "RequestID": detail["RequestID"], "EventTime": time,
            "EventSource": source, "EventName": action, "IdentityType": kind, "IdentityName": name,
            "AccessKeyID": ak, "SourceIPAddress": ip, "Region": region, "ResourceID": resource,
            "ReadOnly": readonly, "ErrorCode": error, "EventDetail": json.dumps(detail)}})

    def user(self, name, identity, *, account=MAIN, policies=(), keys=(), created_minute=0, login_allowed=False, description=""):
        if keys:
            self.actor_keys[(account, name)] = keys[0]
        user = {"AccountId": int(account), "Id": int(identity), "UserName": name,
                "CreateDate": (self.base + timedelta(minutes=created_minute)).isoformat(), "Trn": f"trn:iam::{account}:user/{name}",
                "Description": description}
        self.route(account, "iam", "GetUser", {"User": user}, UserName=name)
        self.route(account, "iam", "ListAttachedUserPolicies",
                   {"AttachedPolicyMetadata": [{"PolicyName": p, "PolicyType": "System" if p == "AdministratorAccess" else "Custom"} for p in policies]}, UserName=name)
        self.route(account, "iam", "ListGroupsForUser", {"UserGroups": []}, list_key="UserGroups", UserName=name)
        self.route(account, "iam", "ListAccessKeys", {"AccessKeyMetadata": [{"AccessKeyId": k, "Status": "Active"} for k in keys]}, UserName=name)
        self.route(account, "iam", "GetLoginProfile", {"LoginProfile": {"UserName": name, "LoginAllowed": login_allowed}}, UserName=name)
        self.route(account, "iam", "GetSecurityConfig", {"UserID": int(identity), "SafeAuthClose": 1}, UserName=name)
        return user

    def role(self, name, identity, *, account=MAIN):
        role = {"RoleId": int(identity), "RoleName": name, "Trn": f"trn:iam::{account}:role/{name}",
                "TrustPolicyDocument": json.dumps({"Statement": [{"Effect": "Allow",
                    "Action": ["sts:AssumeRole" if name == "instance-admin" else "sts:AssumeRoleWithSAML"],
                    "Principal": {"Service": ["ecs"]} if name == "instance-admin" else {"Federated": [f"trn:iam::{account}:saml-provider/cloud-identity"]}}]}),
                "MaxSessionDuration": 3600}
        self.route(account, "iam", "GetRole", {"Role": role}, RoleName=name)
        self.route(account, "iam", "ListAttachedRolePolicies", {"AttachedPolicyMetadata": [
            {"PolicyName": "AdministratorAccess", "PolicyType": "System"}]}, RoleName=name)
        return role

    def common_reads(self):
        for account in self.accounts:
            self.user("inventory-reader", "1100", account=account, keys=["MOCK_READER_KEY"], created_minute=-43200)
            # Add these before computing credential usage from the full event set.
            self.event(1, "iam", "ListUsers", account=account, readonly=True, ip=AUTOMATION_IP)
            self.event(2, "ecs", "DescribeInstances", account=account, readonly=True, ip=AUTOMATION_IP)
            self.event(3, "iam", "CreateUser", account=account, name="inventory-reader", kind="IAMUser",
                       identity="1100", ip=AUTOMATION_IP, request={"UserName": "failed-user"}, error="AccessDenied")
            users = [r["result"]["User"] for r in self.responses if r["account"] == account and r["service"] == "iam" and r["action"] == "GetUser"]
            roles = [r["result"]["Role"] for r in self.responses if r["account"] == account and r["service"] == "iam" and r["action"] == "GetRole"]
            self.route(account, "iam", "ListUsers", {"UserMetadata": users}, list_key="UserMetadata", filters={"Query": "UserName"})
            self.route(account, "iam", "ListRoles", {"RoleMetadata": roles}, list_key="RoleMetadata", filters={"Query": "RoleName"})
            self.route(account, "iam", "ListGroups", {"UserGroups": []}, list_key="UserGroups")
            custom_policies = [r["result"]["Policy"] for r in self.responses if r["account"] == account and r["service"] == "iam" and r["action"] == "GetPolicy" and r["match"]["PolicyType"] == "Custom"]
            self.route(account, "iam", "ListPolicies", {"PolicyMetadata": [{"PolicyName": p["PolicyName"], "PolicyType": "Custom"} for p in custom_policies] + [{"PolicyName": "AdministratorAccess", "PolicyType": "System"}]},
                       list_key="PolicyMetadata", filters={"Query": "PolicyName", "Scope": "PolicyType"})
            self.route(account, "iam", "GetAccountSummary", {"SummaryMap": {"UsersUsage": len(users), "RolesUsage": len(roles), "GroupsUsage": 0, "PoliciesUsage": len(custom_policies)}})
            self.route(account, "iam", "ListAccessKeys", {"AccessKeyMetadata": [{"AccessKeyId": "MOCK_" + account, "Status": "Active"}]})
            key_owners = {"MOCK_" + account: "root"}
            for item in self.responses:
                if item["account"] == account and item["service"] == "iam" and item["action"] == "ListAccessKeys" and "UserName" in item["match"]:
                    key_owners.update({k["AccessKeyId"]: item["match"]["UserName"] for k in item["result"]["AccessKeyMetadata"]})
            for user in users:
                for key, owner in key_owners.items():
                    if owner == user["UserName"]:
                        self.route(account, "iam", "GetUser", {"User": user}, AccessKeyID=key)
            for access_key, owner in key_owners.items():
                used = sorted((item["event"] for item in self.events if item["account"] == account and item["event"]["AccessKeyID"] == access_key), key=lambda e: e["EventTime"])
                last_used = {"Region": used[-1]["Region"], "Service": used[-1]["EventSource"], "RequestTime": used[-1]["EventTime"]} if used else {}
                for match in [{"AccessKeyId": access_key}, {"AccessKeyId": access_key, "UserName": owner}]:
                    self.route(account, "iam", "GetAccessKeyLastUsed", {"AccessKeyLastUsed": last_used}, **match)
            self.route(account, "iam", "ListApiKeys", {"ApiKeys": [], "Total": 0})
            self.route(account, "iam", "ListOIDCProviders", {"OIDCProviders": []}, list_key="OIDCProviders")
            self.route(account, "iam", "ListIdentityProviders", {"IdentityProviders": []}, list_key="IdentityProviders")
            saml = [{"SAMLProviderName": "cloud-identity", "Trn": f"trn:iam::{account}:saml-provider/cloud-identity"}] if any(r["RoleName"].startswith("VolcSSOReserved-") for r in roles) else []
            self.route(account, "iam", "ListSAMLProviders", {"SAMLProviders": saml}, list_key="SAMLProviders")
            for policy_name in ["AdministratorAccess", *[p["PolicyName"] for p in custom_policies]]:
                attached_users = []
                attached_roles = []
                for item in self.responses:
                    if item["account"] != account or item["service"] != "iam" or item["action"] not in {"ListAttachedUserPolicies", "ListAttachedRolePolicies"}:
                        continue
                    if not any(p["PolicyName"] == policy_name for p in item["result"]["AttachedPolicyMetadata"]):
                        continue
                    if "UserName" in item["match"]:
                        user = next(u for u in users if u["UserName"] == item["match"]["UserName"])
                        attached_users.append({"UserName": user["UserName"], "Id": user["Id"]})
                    else:
                        role = next(r for r in roles if r["RoleName"] == item["match"]["RoleName"])
                        attached_roles.append({"RoleName": role["RoleName"], "Id": role["RoleId"]})
                self.route(account, "iam", "ListEntitiesForPolicy", {"PolicyUsers": attached_users, "PolicyRoles": attached_roles, "PolicyUserGroups": [], "Total": len(attached_users) + len(attached_roles), "Limit": 10, "Offset": 0},
                           PolicyName=policy_name, PolicyType="System" if policy_name == "AdministratorAccess" else "Custom")
            self.route(account, "billing", "QueryBalanceAcct", {"AccountID": int(account), "ArrearsBalance": "800" if self.number == 1 and account == MAIN else "0",
                       "AvailableBalance": "0" if self.number == 1 and account == MAIN else "1000", "CashBalance": "0" if self.number == 1 and account == MAIN else "1000",
                       "CreditLimit": "0", "Currency": "CNY", "FreezeAmount": "0"})
            self.route(account, "billing", "ListFinancialRelation", {"List": self.financial_relations if account == MAIN else []},
                       list_key="List", filters={"AccountIDSearchList": "SubAccountID", "Relation": "Relation"})
            self.route(account, "billing", "ListInvitation", {"List": []})
            self.route(account, "billing", "ListRecipientInformation", {"RecipientInformationList": []},
                       list_key="RecipientInformationList")
            orders = [{"OrderID": "order-" + item["event"]["EventID"], "BuyerID": int(account), "PayerID": int(MAIN), "CreateTime": item["event"]["EventTime"]}
                      for item in self.events if item["account"] == account and item["event"]["EventSource"] == "ecs"
                      and item["event"]["EventName"] == "RunInstances" and not item["event"]["ErrorCode"]]
            self.route(account, "billing", "ListOrders", {"OrderInfos": orders}, list_key="OrderInfos", paging="token",
                       filters={"CreateTimeStart": "CreateTime", "CreateTimeEnd": "CreateTime"})
            # Every instance in these synthetic cases is postpaid; none is renewable.
            self.route(account, "billing", "ListAvailableInstances", {"InstanceList": []}, list_key="InstanceList", paging="token",
                       filters={"InstanceIDs": "InstanceID", "Product": "Product"})
            assignments = next((r["result"]["AccountAssignments"] for r in self.responses if r["account"] == account and r["service"] == "cloudidentity" and r["action"] == "ListAccountAssignments"), [])
            self.route(account, "cloudidentity", "GetServiceStatus", {"Instances": [{"InstanceId": "ci-7001", "InstanceName": "identity-center", "Region": "cn-beijing"}] if assignments else []})
            if not any(r["account"] == account and r["service"] == "cloudidentity" and r["action"] == "ListUsers" for r in self.responses):
                self.route(account, "cloudidentity", "ListUsers", {"Users": []}, list_key="Users", paging="page")
            if assignments:
                self.route(account, "cloudidentity", "GetExternalSAMLIdentityProvider", {})
                self.route(account, "cloudidentity", "ListSCIMServerCredentials", {"SCIMServerCredentials": []})
                self.route(account, "cloudidentity", "GetPortalLoginConfig", {"PortalURL": "https://identity.example.net", "Subdomain": "identity"})
                self.route(account, "cloudidentity", "ListPortalLoginSettings", {"PortalLoginSettings": []})
                self.route(account, "cloudidentity", "ListUserProvisionings", {"UserProvisionings": []}, list_key="UserProvisionings", paging="page")
                self.route(account, "cloudidentity", "ListGroups", {"Groups": []}, list_key="Groups", paging="page")
                self.route(account, "cloudidentity", "ListPermissionSetProvisionings", {"PermissionSetProvisionings": [
                    {"PermissionSetId": a["PermissionSetId"], "PermissionSetName": "operations", "TargetId": a["TargetId"]} for a in assignments]},
                    list_key="PermissionSetProvisionings", paging="page", filters={"PermissionSetId": "PermissionSetId", "TargetId": "TargetId"})
                self.route(account, "cloudidentity", "ListTasks", {"Tasks": [
                    {"TaskId": "task-" + a["TargetId"], "PermissionSetId": a["PermissionSetId"], "PrincipalId": a["PrincipalId"], "PrincipalType": a["PrincipalType"], "TargetId": a["TargetId"]} for a in assignments]},
                    list_key="Tasks", paging="page")
                for assignment in assignments:
                    task_id = "task-" + assignment["TargetId"]
                    self.route(account, "cloudidentity", "GetTaskStatus", {"TaskId": task_id, "Status": "Success",
                               "TaskType": "CreateAccountAssignment"}, TaskId=task_id)
            if account == MAIN:
                self.route(account, "organization", "ListOrganizationalUnits", {"SubUnitList": []})
                self.route(account, "organization", "GetAccountSecureContactInfo", {"Email": "admin@example.net",
                           "Phone": "", "EmailVerified": 1, "PhoneVerified": 0}, AccountId=MAIN)
                if not any(r["account"] == account and r["service"] == "organization" and r["action"] == "ListAccounts" for r in self.responses):
                    self.route(account, "organization", "ListAccounts", {"AccountList": []}, list_key="AccountList")
            self.route(account, "ecs", "DescribeRegions", {"Regions": [{"RegionId": region} for region in REGIONS]},
                       list_key="Regions", paging="token", filters={"RegionIds": "RegionId"})
            for region in REGIONS:
                if not any(r["account"] == account and r["service"] == "ecs" and r["action"] == "DescribeInstances" and r["region"] == region for r in self.responses):
                    instances = [{"InstanceId": "i-normal", "InstanceName": "business-web", "Status": "RUNNING",
                                  "InstanceChargeType": "PostPaid", "CreatedAt": (self.base - timedelta(days=210)).isoformat()}] if account == MAIN and region == "cn-beijing" else []
                    self.route(account, "ecs", "DescribeInstances", {"Instances": instances}, region=region,
                               list_key="Instances", paging="token", filters={"InstanceIds": "InstanceId", "InstanceName": "InstanceName", "InstanceChargeType": "InstanceChargeType"})
            self.route(account, "iam", "GetPolicy", {"Policy": {"PolicyName": "AdministratorAccess",
                       "PolicyType": "System", "PolicyDocument": policy(["*"])}},
                       PolicyName="AdministratorAccess", PolicyType="System")
            self.route(account, "config", "ListConformancePacks", {"ConformancePacks": []})
            self.route(account, "config", "DescribeConfigurationRecorders", {"ConfigurationRecorders": [], "MaxResults": 10, "NextToken": ""})
            self.route(account, "config", "DescribeConformancePacks", {"ConformancePacks": []})
            self.route(account, "cloudtrail", "DescribeTrails", {"Trails": []})
            self.route(account, "resourcecenter", "GetResourceCenterStatus", {"ServiceStatus": "Enabled", "InitStatus": "Finished"})
            self.route(account, "resourcecenter", "GetMultiAccountResourceCenterStatus", {"ServiceStatus": "Enabled", "InitStatus": "Finished"})

    def result(self):
        self.common_reads()
        resources = [{"AccountID": int(route["account"]), "ResourceID": instance["InstanceId"],
                      "ResourceName": instance["InstanceName"], "Region": route["region"], "Service": "ecs"}
                     for route in self.responses if route["service"] == "ecs" and route["action"] == "DescribeInstances"
                     for instance in route["result"]["Instances"]]
        return {"source": "synthetic", "case": self.number, "page_size": 3, "accounts": self.accounts,
                "events": self.events, "responses": self.responses, "costs": self.costs, "resources": resources,
                "ip_locations": {ip: IP_LOOKUPS["responses"][ip] for ip in sorted({e["event"]["SourceIPAddress"] for e in self.events})},
                "ip_location_source": {k: IP_LOOKUPS[k] for k in ["source", "retrieved_at"]}}


def sso(builder, members, actor="resource-bot"):
    b = builder
    user = {"UserId": "5001", "UserName": "operator"}
    permission = {"PermissionSetId": "6001", "Name": "operations", "SessionDuration": 3600}
    assignments = []
    b.event(14, "cloudidentity", "CreateUser", kind="IAMUser", name=actor, identity="1001", request={"UserName": "operator"}, response=user)
    b.event(15, "cloudidentity", "CreatePermissionSet", kind="IAMUser", name=actor, identity="1001", request={"Name": "operations"}, response={"PermissionSetId": "6001"})
    b.event(15.5, "cloudidentity", "AddSystemPolicyToPermissionSet", kind="IAMUser", name=actor, identity="1001",
            request={"PermissionSetId": "6001", "PermissionPolicyName": "AdministratorAccess"})
    for index, account in enumerate([MAIN, *members]):
        assignment = {"PrincipalId": "5001", "PrincipalType": "User", "PermissionSetId": "6001", "TargetId": account}
        assignments.append(assignment)
        correlation = f"mock-provision-{b.number}-{account}"
        role_id = str(9002 + int(account) - int(MAIN))
        b.event(16 + index * 2, "cloudidentity", "CreateAccountAssignment", kind="IAMUser", name=actor, identity="1001",
                request=assignment, response={"TaskId": "task-" + account}, request_id=correlation)
        b.event(17 + index * 2, "iam", "CreateRole", account=account, kind="Service", name="ServiceRoleForCloudIdentity", identity="8001",
                request={"RoleName": "VolcSSOReserved-operator"}, response={"Role": {"RoleId": int(role_id), "RoleName": "VolcSSOReserved-operator"}}, request_id=correlation)
        b.event(18 + index * 2, "iam", "AttachRolePolicy", account=account, kind="Service", name="ServiceRoleForCloudIdentity", identity="8001",
                request={"RoleName": "VolcSSOReserved-operator", "PolicyName": "AdministratorAccess", "PolicyType": "System"})
        b.role("VolcSSOReserved-operator", role_id, account=account)
    b.route(MAIN, "cloudidentity", "ListUsers", {"Users": [user]}, list_key="Users", paging="page")
    b.route(MAIN, "cloudidentity", "GetUser", user, UserId="5001")
    b.route(MAIN, "cloudidentity", "ListPermissionSets", {"PermissionSets": [permission]}, list_key="PermissionSets", paging="page")
    b.route(MAIN, "cloudidentity", "ListAccountAssignments", {"AccountAssignments": assignments}, list_key="AccountAssignments", paging="page",
            filters={key: key for key in ["PrincipalId", "PrincipalType", "PermissionSetId", "TargetId"]})
    b.route(MAIN, "cloudidentity", "GetPermissionSet", permission, PermissionSetId="6001")
    b.route(MAIN, "cloudidentity", "ListPermissionPoliciesInPermissionSet", {"PermissionPolicies": [{"PermissionPolicyName": "AdministratorAccess", "PermissionPolicyType": "System"}]},
            list_key="PermissionPolicies", paging="page", PermissionSetId="6001")
    return assignments


def assign_new_member(b, account, minute, assignments, ip=None):
    assignment = {"PrincipalId": "5001", "PrincipalType": "User", "PermissionSetId": "6001", "TargetId": account}
    assignments.append(assignment)
    role_id = str(9002 + int(account) - int(MAIN))
    b.event(minute, "cloudidentity", "CreateAccountAssignment", kind="AssumedRole", name="VolcSSOReserved-operator", identity="9002", ip=ip, request=assignment, response={"TaskId": "task-" + account})
    b.event(minute + 1, "iam", "CreateRole", account=account, kind="Service", name="ServiceRoleForCloudIdentity", identity="8001",
            request={"RoleName": "VolcSSOReserved-operator"}, response={"Role": {"RoleId": int(role_id), "RoleName": "VolcSSOReserved-operator"}})
    b.event(minute + 2, "iam", "AttachRolePolicy", account=account, kind="Service", name="ServiceRoleForCloudIdentity", identity="8001",
            request={"RoleName": "VolcSSOReserved-operator", "PolicyName": "AdministratorAccess", "PolicyType": "System"})
    b.role("VolcSSOReserved-operator", role_id, account=account)


def identity_chain(b):
    b.event(5, "signin", "ConsoleSignIn", response={"LoginResult": "Success"})
    b.event(6, "iam", "CreateRole", request={"RoleName": "instance-admin"}, response={"Role": {"RoleId": 9001, "RoleName": "instance-admin"}})
    b.event(7, "iam", "AttachRolePolicy", request={"RoleName": "instance-admin", "PolicyName": "AdministratorAccess", "PolicyType": "System"})
    b.event(8, "ecs", "RunInstances", resource="i-bootstrap", request={"InstanceTypeId": "ecs.g4i.large", "InstanceChargeType": "PostPaid"}, response={"InstanceIds": ["i-bootstrap"]})
    b.event(9, "ecs", "AssociateInstancesIamRole", resource="i-bootstrap", request={"InstanceIds": ["i-bootstrap"], "IamRoleName": "instance-admin"})
    session = {"CreationDate": (b.base + timedelta(minutes=9)).isoformat(),
               "SessionIssuer": {"AccountID": MAIN, "Type": "Role", "PrincipalID": "9001", "UserName": "instance-admin", "TRN": f"trn:iam::{MAIN}:role/instance-admin"}}
    b.event(10, "iam", "CreateUser", kind="AssumedRole", name="instance-admin", identity="9001", ip=INSTANCE_EGRESS_IP,
            session=session, request={"UserName": "resource-bot"}, response={"User": {"Id": 1001, "UserName": "resource-bot"}})
    b.event(11, "iam", "AttachUserPolicy", kind="AssumedRole", name="instance-admin", identity="9001", ip=INSTANCE_EGRESS_IP,
            session=session, request={"UserName": "resource-bot", "PolicyName": "AdministratorAccess", "PolicyType": "System"})
    b.event(12, "iam", "CreateAccessKey", kind="AssumedRole", name="instance-admin", identity="9001", ip=INSTANCE_EGRESS_IP, session=session,
            request={"UserName": "resource-bot"}, response={"AccessKey": {"AccessKeyId": "MOCK_RESOURCE_BOT", "Status": "Active"}})
    b.event(12.5, "iam", "CreateLoginProfile", kind="AssumedRole", name="instance-admin", identity="9001", ip=INSTANCE_EGRESS_IP, session=session,
            request={"UserName": "resource-bot", "LoginAllowed": True})
    b.user("resource-bot", "1001", policies=["AdministratorAccess"], keys=["MOCK_RESOURCE_BOT"], created_minute=10, login_allowed=True)
    b.role("instance-admin", "9001")


def resource_case(b):
    identity_chain(b)
    b.accounts.extend([MEMBER, SECOND])
    members = [{"AccountId": MEMBER, "AccountName": "project-one", "Email": "", "Phone": ""},
               {"AccountId": SECOND, "AccountName": "project-two", "Email": "", "Phone": ""}]
    b.event(13, "organization", "CreateAccount", kind="IAMUser", name="resource-bot", identity="1001",
            request={"AccountName": members[0]["AccountName"]}, response={"AccountId": MEMBER})
    b.event(14, "billing", "CreateFinancialRelation", request={"SubAccountID": int(MEMBER), "Relation": 4})
    assignments = sso(b, [MEMBER])
    b.route(MAIN, "organization", "DescribeOrganization", {"Organization": {"ID": "7001", "Owner": MAIN}, "Owner": {"AccountID": int(MAIN)}})
    b.route(MAIN, "organization", "ListAccounts", {"AccountList": [{"AccountID": m["AccountId"], "AccountName": m["AccountName"], "Owner": MAIN} for m in members]}, list_key="AccountList")
    b.route(MAIN, "organization", "ListInvitations", {"InvitationList": []}, list_key="InvitationList")
    for member in members:
        b.route(MAIN, "organization", "DescribeAccount", {"Account": {"AccountID": member["AccountId"], "AccountName": member["AccountName"], "Owner": MAIN}}, AccountId=member["AccountId"])
        b.route(MAIN, "organization", "GetAccountSecureContactInfo", {"Email": "", "Phone": "", "EmailVerified": 0, "PhoneVerified": 0}, AccountId=member["AccountId"])
    b.event(24, "signin", "ConsoleSignIn", account=MEMBER, kind="AssumedRole", name="VolcSSOReserved-operator", identity="9102",
            ip=MEMBER_IP, response={"LoginResult": "Success", "LoginType": "SAML"})
    instances = []
    for index, region in enumerate(["ap-southeast-3", "cn-beijing"]):
        instance = {"InstanceId": f"i-project-{index}", "InstanceName": "worker", "Status": "RUNNING", "InstanceTypeId": "ecs.g4i.large", "InstanceChargeType": "PostPaid"}
        instances.append(instance)
        b.event(25 + index, "ecs", "RunInstances", account=MEMBER, kind="AssumedRole", name="VolcSSOReserved-operator", identity="9102",
                ip=MEMBER_IP, request={"InstanceTypeId": instance["InstanceTypeId"], "InstanceChargeType": "PostPaid"}, response={"InstanceIds": [instance["InstanceId"]]},
                resource=instance["InstanceId"], region=region)
        b.route(MEMBER, "ecs", "DescribeInstances", {"Instances": [instance]}, region=region,
                list_key="Instances", paging="token", filters={"InstanceIds": "InstanceId", "InstanceName": "InstanceName", "InstanceChargeType": "InstanceChargeType"})
        for account in [MAIN, SECOND]:
            normal = [{"InstanceId": "i-normal", "InstanceName": "business-web", "Status": "RUNNING", "InstanceTypeId": "ecs.g4i.large", "InstanceChargeType": "PostPaid",
                       "CreatedAt": (b.base - timedelta(days=210)).isoformat()}] if account == MAIN and region == "cn-beijing" else []
            b.route(account, "ecs", "DescribeInstances", {"Instances": normal}, region=region,
                    list_key="Instances", paging="token", filters={"InstanceIds": "InstanceId", "InstanceName": "InstanceName", "InstanceChargeType": "InstanceChargeType"})
        for account in [MAIN, MEMBER, SECOND]:
            b.route(account, "vpc", "DescribeEipAddresses", {"EipAddresses": []}, region=region, list_key="EipAddresses", paging="token")
    for region in ["cn-shanghai", "cn-guangzhou", "ap-southeast-1"]:
        for account in [MAIN, MEMBER, SECOND]:
            b.route(account, "ecs", "DescribeInstances", {"Instances": []}, region=region, list_key="Instances", paging="token", filters={"InstanceIds": "InstanceId", "InstanceName": "InstanceName", "InstanceChargeType": "InstanceChargeType"})
            b.route(account, "vpc", "DescribeEipAddresses", {"EipAddresses": []}, region=region, list_key="EipAddresses", paging="token")
    b.event(28, "ecs", "DeleteInstances", kind="IAMUser", name="resource-bot", identity="1001", ak="MOCK_RESOURCE_BOT",
            ip=OPERATOR_IP, request={"InstanceIds": ["i-bootstrap"]}, resource="i-bootstrap", response={"InstanceIds": ["i-bootstrap"]})
    b.event(b.today - 10, "account", "UpdatePassword", ip=OFFICE_IP, request={"PasswordChanged": True})
    b.event(b.today, "signin", "ConsoleSignIn", kind="AssumedRole", name="VolcSSOReserved-operator", identity="9002", ip=SSO_IP,
            response={"LoginResult": "Success", "LoginType": "SAML"})
    b.event(b.today + 1, "organization", "CreateAccount", kind="AssumedRole", name="VolcSSOReserved-operator", identity="9002", ip=SSO_IP,
            request={"AccountName": "project-two"}, response={"AccountId": SECOND})
    b.event(b.today + 2, "billing", "CreateFinancialRelation", request={"SubAccountID": int(SECOND), "Relation": 4})
    b.financial_relations = [{"MajorAccountID": int(MAIN), "SubAccountID": int(m["AccountId"]), "RelationID": "relation-" + m["AccountId"],
                             "Relation": 4, "RelationDesc": "财务托管", "StatusDesc": "已生效"} for m in members]
    assign_new_member(b, SECOND, b.today + 3, assignments, ip=SSO_IP)
    current = b.now.strftime("%Y-%m-01")
    last = (b.now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m-01")
    month_index = b.now.year * 12 + b.now.month - 1
    periods = [f"{(month_index - offset) // 12:04d}-{(month_index - offset) % 12 + 1:02d}-01" for offset in range(7)]
    rows = [{"period": p, "product": "ecs", "instance_no": "i-normal", "region_code": "cn-beijing", "project": "normal",
             "charge_item_code": "ecs.compute", "amount": 100} for p in periods]
    rows.append({"period": current, "product": "ecs", "instance_no": "i-project-0", "region_code": "ap-southeast-3", "project": "default",
                 "charge_item_code": "ecs.compute", "amount": 800})
    b.costs[MAIN] = rows
    b.costs[MEMBER] = [r for r in rows if r["instance_no"].startswith("i-project-")]
    for account in [MAIN, MEMBER]:
        for period in periods:
            bills = []
            details = []
            for row in b.costs[account]:
                if row["period"] != period:
                    continue
                owner = MAIN if row["instance_no"] == "i-normal" else MEMBER
                bill = {"BillID": "bill-" + period + "-" + row["instance_no"], "BillPeriod": period[:7], "Product": row["product"], "ProductZh": "云服务器",
                        "OwnerID": owner, "PayerID": MAIN, "Currency": "CNY", "OriginalBillAmount": str(row["amount"]), "PayableAmount": str(row["amount"]),
                        "DiscountBillAmount": str(row["amount"]),
                        "PaidAmount": "0" if b.number == 1 and owner == MEMBER else str(row["amount"]),
                        "UnpaidAmount": str(row["amount"]) if b.number == 1 and owner == MEMBER else "0"}
                bills.append(bill)
                details.append({key: value for key, value in bill.items() if key not in {"PaidAmount", "UnpaidAmount"}} | {
                    "BillDetailId": "detail-" + row["instance_no"], "InstanceNo": row["instance_no"], "RegionCode": row["region_code"], "Project": row["project"], "ChargeItemCode": row["charge_item_code"],
                    "ExpenseDate": (b.base + timedelta(minutes=25)).strftime("%Y-%m-%d") if owner == MEMBER else period,
                    "ExpenseBeginTime": (b.base + timedelta(minutes=25)).isoformat() if owner == MEMBER else period + "T00:00:00+00:00",
                    "ExpenseEndTime": b.now.isoformat() if owner == MEMBER else period + "T01:00:00+00:00"})
            filters = {"OwnerID": "OwnerID", "PayerID": "PayerID", "Product": "Product"}
            for action in ["ListBill", "ListBillOverviewByProd"]:
                values = bills if action == "ListBill" else [{k: v for k, v in bill.items() if k != "BillID"} for bill in bills]
                b.route(account, "billing", action, {"List": values}, list_key="List", filters=filters, BillPeriod=period[:7])
            b.route(account, "billing", "ListBillDetail", {"List": details}, list_key="List", filters=filters | {"InstanceNo": "InstanceNo", "Project": "Project"}, BillPeriod=period[:7])
            amortized = [{k: v for k, v in item.items() if k != "BillDetailId"} | {
                "AmortizedMonth": period[:7], "AmortizedDay": (b.base + timedelta(minutes=25)).strftime("%Y-%m-%d") if item["InstanceNo"] == "i-project-0" else period,
                "DailyAmortizedOriginalBillAmount": item["OriginalBillAmount"], "DailyAmortizedPayableAmount": item["PayableAmount"]} for item in details]
            b.route(account, "billing", "ListAmortizedCostBillDaily", {"List": amortized}, list_key="List",
                    filters=filters | {"InstanceNo": "InstanceNo", "AmortizedMonth": "AmortizedMonth", "AmortizedDay": "AmortizedDay"}, BillPeriod=period[:7])


def make_scenario(number, now=None):
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    b = Builder(number, now)
    if number in {1, 3, 5, 7, 8, 10}:
        resource_case(b)
    elif number == 2:
        b.user("member-builder", "1001", policies=["AdministratorAccess"], keys=["MOCK_MEMBER_BUILDER"], created_minute=5)
        b.event(5, "iam", "CreateUser", request={"UserName": "member-builder"}, response={"User": {"Id": 1001}})
        b.event(6, "iam", "AttachUserPolicy", request={"UserName": "member-builder", "PolicyName": "AdministratorAccess", "PolicyType": "System"})
        b.event(6.5, "iam", "CreateAccessKey", request={"UserName": "member-builder"}, response={"AccessKey": {"AccessKeyId": "MOCK_MEMBER_BUILDER"}})
        b.event(7, "organization", "CreateOrganization", kind="IAMUser", name="member-builder", identity="1001", response={"OrganizationId": "7001"})
        members = [{"AccountId": f"210000020{i}", "AccountName": f"project-{i}"} for i in range(1, 5)]
        b.accounts.extend(m["AccountId"] for m in members)
        b.event(10, "organization", "CreateAccount", kind="IAMUser", name="member-builder", identity="1001",
                request={"AccountName": members[0]["AccountName"]}, response={"AccountId": members[0]["AccountId"]})
        assignments = sso(b, [members[0]["AccountId"]], actor="member-builder")
        for index, member in enumerate(members):
            if index:
                minute = 30 + index * 5
                ip = SSO_IP if index % 2 else MEMBER_IP
                b.event(minute, "organization", "CreateAccount", kind="AssumedRole", name="VolcSSOReserved-operator", identity="9002",
                        ip=ip, request={"AccountName": member["AccountName"]}, response={"AccountId": member["AccountId"]})
                assign_new_member(b, member["AccountId"], minute + 1, assignments, ip=ip)
        b.route(MAIN, "organization", "ListAccounts", {"AccountList": [{"AccountID": m["AccountId"], "AccountName": m["AccountName"], "Owner": MAIN} for m in members]}, list_key="AccountList")
        b.route(MAIN, "organization", "DescribeOrganization", {"Organization": {"ID": "7001", "Owner": MAIN}, "Owner": {"AccountID": int(MAIN)}})
        b.route(MAIN, "organization", "ListInvitations", {"InvitationList": []}, list_key="InvitationList")
        for member in members:
            b.route(MAIN, "organization", "DescribeAccount", {"Account": {"AccountID": member["AccountId"], "AccountName": member["AccountName"], "Owner": MAIN}}, AccountId=member["AccountId"])
            b.route(MAIN, "organization", "GetAccountSecureContactInfo", {"Email": "", "Phone": "", "EmailVerified": 0, "PhoneVerified": 0}, AccountId=member["AccountId"])
    elif number == 4:
        b.event(5, "signin", "ConsoleSignIn", response={"LoginResult": "Success", "LoginType": "Name"})
        for minute, source, action in [(6, "iam", "ListUsers"), (7, "iam", "ListRoles"), (8, "billing", "QueryBalanceAcct")]:
            b.event(minute, source, action, readonly=True)
    elif number == 6:
        b.event(4, "iam", "CreateUser", request={"UserName": "profile"}, response={"User": {"Id": 1003, "UserName": "profile"}})
        b.event(5, "iam", "CreateUser", request={"UserName": "svc-sync"}, response={"User": {"Id": 1001, "UserName": "svc-sync"}})
        b.event(6, "iam", "AttachUserPolicy", request={"UserName": "svc-sync", "PolicyName": "ProfileWrite", "PolicyType": "Custom"})
        b.event(7, "iam", "CreateAccessKey", request={"UserName": "svc-sync"}, response={"AccessKey": {"AccessKeyId": "MOCK_OLD_USER"}})
        b.event(8, "iam", "UpdateUser", kind="IAMUser", name="svc-sync", identity="1001", ak="MOCK_OLD_USER", request={"UserName": "profile", "NewDescription": "v2"})
        b.event(9, "iam", "DeleteAccessKey", request={"UserName": "svc-sync", "AccessKeyId": "MOCK_OLD_USER"})
        b.event(9.5, "iam", "DetachUserPolicy", request={"UserName": "svc-sync", "PolicyName": "ProfileWrite", "PolicyType": "Custom"})
        b.event(10, "iam", "DeleteUser", request={"UserName": "svc-sync"})
        b.event(b.today, "iam", "CreateUser", request={"UserName": "svc-sync"}, response={"User": {"Id": 1002, "UserName": "svc-sync"}})
        b.event(b.today + 1, "iam", "AttachUserPolicy", request={"UserName": "svc-sync", "PolicyName": "ProfileRead", "PolicyType": "Custom"})
        b.user("svc-sync", "1002", policies=["ProfileRead"], created_minute=b.today)
        b.user("profile", "1003", created_minute=4, description="v2")
        b.route(MAIN, "iam", "GetAccessKeyLastUsed", {}, AccessKeyId="MOCK_OLD_USER",
                error=["AccessKeyNotExist", "The requested access key no longer exists"])
        for name, actions in [("ProfileRead", ["iam:GetUser"]), ("ProfileWrite", ["iam:GetUser", "iam:UpdateUser"])]:
            b.route(MAIN, "iam", "GetPolicy", {"Policy": {"PolicyName": name, "PolicyType": "Custom", "PolicyDocument": policy(actions, f"trn:iam::{MAIN}:user/profile")}}, PolicyName=name, PolicyType="Custom")
    elif number == 9:
        b.event(5, "iam", "CreateUser", request={"UserName": "mail-admin"}, response={"User": {"Id": 1001, "UserName": "mail-admin"}})
        b.event(6, "iam", "AttachUserPolicy", request={"UserName": "mail-admin", "PolicyName": "AdministratorAccess", "PolicyType": "System"})
        b.event(6.5, "iam", "CreateAccessKey", request={"UserName": "mail-admin"}, response={"AccessKey": {"AccessKeyId": "MOCK_MAIL_ADMIN"}})
        b.user("mail-admin", "1001", policies=["AdministratorAccess"], keys=["MOCK_MAIL_ADMIN"], created_minute=5)
        sso(b, [], actor="mail-admin")
        b.event(b.today, "signin", "ConsoleSignIn", kind="AssumedRole", name="VolcSSOReserved-operator", identity="9002", ip=SSO_IP, response={"LoginResult": "Success", "LoginType": "SAML"})
        # A synthetic console event, not a newly invented public query API.
        b.event(b.today + 1, "message", "UpdateMessageContact", kind="AssumedRole", name="VolcSSOReserved-operator", identity="9002", ip=SSO_IP,
                request={"ContactId": "contact-1", "ContactType": "Notification", "Email": "notice@example.net"},
                response={"ContactId": "contact-1", "Email": "notice@example.net", "Status": "Verified"})
    else:
        raise ValueError("Case must be 1..10")
    return b.result()
