"""Ephemeral, project-scoped TLS read-only role for cloud read-back.

The role trusts only the current caller, carries the eight TLS read actions
scoped to one project/topic, lives for the duration of a single onboard.py run
and is deleted in a finally block. Credentials are never printed or persisted.
"""
from __future__ import annotations

import json
import secrets
import time

import ecs_run

READ_ACTIONS = [
    "tls:DescribeHostGroup",
    "tls:DescribeHostGroups",
    "tls:DescribeRule",
    "tls:DescribeRules",
    "tls:DescribeIndex",
    "tls:DescribeTopic",
    "tls:DescribeTopics",
    "tls:DescribeProject",
    "tls:SearchLogs",
]


class ReadbackError(RuntimeError):
    pass


def caller_identity(region: str) -> dict:
    out = ecs_run.ve(["sts", "GetCallerIdentity", "--region", region, "--output", "json"], timeout=40)
    return out.get("Result", {})


def _iam(args: list[str], timeout: int = 60) -> dict:
    return ecs_run.ve(["iam", *args, "--output", "json"], timeout=timeout)


def _policy_document(account: int, region: str, project_id: str, topic_id: str) -> dict:
    return {
        "Statement": [
            {
                "Effect": "Allow",
                "Action": READ_ACTIONS,
                "Resource": [
                    f"trn:tls:{region}:{account}:project/{project_id}",
                    # DescribeTopics (topic listing) authorises against the
                    # project scope, not the single-topic ARN.
                    f"trn:tls:{region}:{account}:project/{project_id}/*",
                    f"trn:tls:{region}:{account}:project/{project_id}/topic/{topic_id}",
                ],
            },
            {
                # APMPlus span read-back for the app service.
                "Effect": "Allow",
                "Action": ["apmplus_server:ListService", "apmplus_server:ListSpan"],
                "Resource": ["*"],
            },
        ]
    }


class EphemeralReadbackRole:
    """Context manager: create role -> yield TRN -> delete role and verify."""

    def __init__(self, ctx: dict, name_prefix: str = "opc-obs-readback"):
        self.ctx = ctx
        self.region = ctx["region"]
        self.project_id = ctx["tls"]["projectId"]
        self.topic_id = ctx["tls"]["topicId"]
        suffix = secrets.token_hex(3)
        stamp = time.strftime("%H%M%S", time.gmtime())
        self.role_name = f"{name_prefix}-{stamp}-{suffix}"[:64]
        self.policy_name = f"{self.role_name}-policy"[:64]
        self.account = int(ctx.get("accountId") or 0)
        self.trust_trn = ctx.get("tls", {}).get("readbackTrustTrn") or ""
        self.role_trn = ""
        self.created = False
        self.cleanup: dict = {"roleName": self.role_name, "deleted": False}

    def __enter__(self) -> str:
        identity = caller_identity(self.region)
        self.account = self.account or int(identity.get("AccountId") or 0)
        if not self.account:
            raise ReadbackError("cannot resolve account id for the ephemeral read-back role")
        self.trust_trn = self.trust_trn or identity.get("Trn") or ""
        if not self.trust_trn:
            raise ReadbackError("cannot resolve caller TRN for the role trust policy")
        doc = _policy_document(self.account, self.region, self.project_id, self.topic_id)
        _iam(["CreatePolicy", "--PolicyName", self.policy_name,
              "--Description", "Temporary TLS read-only scope created by opc observability onboarding",
              "--PolicyDocument", json.dumps(doc)])
        trust = {"Statement": [{"Effect": "Allow", "Action": ["sts:AssumeRole"],
                                "Principal": {"IAM": [self.trust_trn]}}]}
        try:
            _iam(["CreateRole", "--RoleName", self.role_name, "--MaxSessionDuration", "3600",
                  "--Description", "Temporary TLS read-only role created by opc observability onboarding",
                  "--TrustPolicyDocument", json.dumps(trust)])
        except Exception:
            self._delete_policy()
            raise
        self.created = True
        try:
            _iam(["AttachRolePolicy", "--RoleName", self.role_name, "--PolicyName", self.policy_name,
                  "--PolicyType", "Custom"])
        except Exception:
            self.cleanup = self.delete()
            raise
        self.role_trn = f"trn:iam::{self.account}:role/{self.role_name}"
        return self.role_trn

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.cleanup = self.delete()
        return False

    def _delete_policy(self) -> None:
        try:
            _iam(["DeletePolicy", "--PolicyName", self.policy_name])
        except Exception:
            pass

    def delete(self) -> dict:
        steps = {}
        for label, args in (
            ("detach", ["DetachRolePolicy", "--RoleName", self.role_name,
                        "--PolicyName", self.policy_name, "--PolicyType", "Custom"]),
            ("deleteRole", ["DeleteRole", "--RoleName", self.role_name]),
            ("deletePolicy", ["DeletePolicy", "--PolicyName", self.policy_name]),
        ):
            try:
                _iam(args)
                steps[label] = "ok"
            except Exception as exc:  # already gone / transient
                steps[label] = f"error: {str(exc)[:160]}"
        verified = False
        try:
            _iam(["GetRole", "--RoleName", self.role_name])
        except Exception as exc:
            verified = any(tag in str(exc) for tag in ("404", "NotFound", "not found", "NotExist"))
        return {"roleName": self.role_name, "deleted": verified, "steps": steps,
                "deleteVerified": verified}
