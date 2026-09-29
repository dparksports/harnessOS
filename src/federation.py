"""The federation protocol (M13): independent harnessOS instances exchange
verified facts and packaged skills via a shared gossip directory.

Each instance writes its public artifacts (facts, skills) to a shared
federation directory. Other instances scan the directory and import new
artifacts. The protocol is eventual-consistency gossip: no coordinator,
no locks — each instance is autonomous and merges what it sees.
"""

import json
import os
import shutil

from ledger import verify_chain
from protocol import canonicalize


class Federation:
    def __init__(self, local_runs_dir: str, gossip_dir: str,
                 instance_name: str):
        self.local_dir = os.path.abspath(local_runs_dir)
        self.gossip_dir = os.path.abspath(gossip_dir)
        self.instance_name = instance_name
        os.makedirs(self.gossip_dir, exist_ok=True)
        self._inbox = os.path.join(self.gossip_dir, instance_name)
        os.makedirs(self._inbox, exist_ok=True)

    def publish_fact(self, fact_content: dict) -> str:
        """Publish a verified fact to the federation for other instances."""
        cid = fact_content.get("claim_id", "unknown")
        payload = {"instance": self.instance_name, "kind": "fact",
                   "claim_id": cid, "content": fact_content}
        path = os.path.join(self._inbox, f"fact-{cid[:24]}.json")
        with open(path, "w") as f:
            json.dump(payload, f, sort_keys=True)
        return path

    def publish_skill(self, skill_name: str, skill_content: dict) -> str:
        """Publish a skill for other instances to install."""
        payload = {"instance": self.instance_name, "kind": "skill",
                   "skill_name": skill_name, "content": skill_content}
        path = os.path.join(self._inbox, f"skill-{skill_name}.json")
        with open(path, "w") as f:
            json.dump(payload, f, sort_keys=True)
        return path

    def scan(self) -> list:
        """Scan the gossip directory for artifacts from other instances."""
        results = []
        if not os.path.isdir(self.gossip_dir):
            return results
        for name in sorted(os.listdir(self.gossip_dir)):
            peer_dir = os.path.join(self.gossip_dir, name)
            if not os.path.isdir(peer_dir) or name == self.instance_name:
                continue
            for fname in sorted(os.listdir(peer_dir)):
                if not fname.endswith(".json"):
                    continue
                path = os.path.join(peer_dir, fname)
                try:
                    with open(path) as f:
                        data = json.load(f)
                    results.append(data)
                except (json.JSONDecodeError, OSError):
                    continue
        return results

    def import_facts(self, registry) -> int:
        """Import verified facts from other instances into the local registry."""
        imported = 0
        for item in self.scan():
            if item.get("kind") != "fact":
                continue
            cid = item.get("claim_id", "")
            existing = registry.fact_for_claim(cid)
            if existing is not None:
                continue
            registry.register(
                "fact", f"federated-fact:{cid[:24]}", item.get("content", {}),
                created_by=f"federation:{item.get('instance', '?')}")
            imported += 1
        return imported

    def import_skills(self, registry) -> int:
        """Import skills from other instances."""
        imported = 0
        for item in self.scan():
            if item.get("kind") != "skill":
                continue
            name = item.get("skill_name", "")
            if registry.by_name(name) is not None:
                continue
            registry.register("skill", name, item.get("content", {}),
                              created_by=f"federation:{item.get('instance', '?')}")
            imported += 1
        return imported
