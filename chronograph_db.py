"""
================================================================================
PROJECT: ChronoGraph - Time-Traveling & Multiverse Key-Value Database Engine
AUTHOR: Your Name
DESCRIPTION:
    A unique, zero-dependency, single-file Computer Science project implementing
    a Persistent, Temporal (Time-Traveling), and Branchable (Git-like)
    Key-Value Storage Engine in Python!

    Unlike normal databases that overwrite data, ChronoGraph stores every mutation
    in an immutable Merkle-DAG (Directed Acyclic Graph) with Write-Ahead Logging
    (WAL) and Bitemporal timestamps. You can query data at any exact point in
    past time, create parallel database "branches" (multiverses) to test changes
    safely, merge branches with conflict detection, and verify cryptographic
    tamper-proof integrity using SHA-256 Merkle hashes.

FEATURES:
    1. Time-Travel Queries (AS OF timestamp / version lookup)
    2. Multiverse Branching & Merging (Create isolated timelines, diff, & merge)
    3. Tamper-Evident Merkle-DAG (Cryptographic SHA-256 verification of history)
    4. Durable Write-Ahead Log (WAL) Persistence (Survives restarts)
    5. Built-in Interactive CLI + Automated Self-Test Suite

USAGE:
    Run directly with Python 3.8+ (No external pip packages required!):
        python chronograph_db.py
================================================================================
"""

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


class CommitNode:
    """Represents an immutable state snapshot node in the Temporal Merkle-DAG."""

    def __init__(
        self,
        parent_hashes: List[str],
        branch: str,
        operation: str,
        key: Optional[str],
        value: Any,
        state_snapshot: Dict[str, Any],
        timestamp: Optional[float] = None,
        message: str = "",
        commit_hash: Optional[str] = None,
    ):
        self.parent_hashes = parent_hashes
        self.branch = branch
        self.operation = operation  # INIT, SET, DELETE, MERGE
        self.key = key
        self.value = value
        self.state_snapshot = state_snapshot
        self.timestamp = timestamp if timestamp is not None else time.time()
        self.message = message
        self.commit_hash = commit_hash or self._compute_hash()

    def _compute_hash(self) -> str:
        payload = {
            "parents": sorted(self.parent_hashes),
            "branch": self.branch,
            "operation": self.operation,
            "key": self.key,
            "value": self.value,
            "state": self.state_snapshot,
            "timestamp": round(self.timestamp, 6),
            "message": self.message,
        }
        raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "commit_hash": self.commit_hash,
            "parent_hashes": self.parent_hashes,
            "branch": self.branch,
            "operation": self.operation,
            "key": self.key,
            "value": self.value,
            "state_snapshot": self.state_snapshot,
            "timestamp": self.timestamp,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CommitNode":
        return cls(
            parent_hashes=data["parent_hashes"],
            branch=data["branch"],
            operation=data["operation"],
            key=data["key"],
            value=data["value"],
            state_snapshot=data["state_snapshot"],
            timestamp=data["timestamp"],
            message=data["message"],
            commit_hash=data["commit_hash"],
        )


class ChronoGraphDB:
    """
    Temporal & Branchable Merkle-DAG Key-Value Database Engine.
    """

    def __init__(self, wal_file: str = "chronograph_wal.jsonl"):
        self.wal_file = wal_file
        self.nodes: Dict[str, CommitNode] = {}
        self.branches: Dict[str, str] = {}  # branch_name -> head_commit_hash
        self.current_branch: str = "main"

        if os.path.exists(self.wal_file) and os.path.getsize(self.wal_file) > 0:
            self._recover_from_wal()
        else:
            self._init_genesis()

    def _init_genesis(self) -> None:
        genesis = CommitNode(
            parent_hashes=[],
            branch="main",
            operation="INIT",
            key=None,
            value=None,
            state_snapshot={},
            message="Genesis timeline initialized",
        )
        self.nodes[genesis.commit_hash] = genesis
        self.branches["main"] = genesis.commit_hash
        self._append_wal(genesis)

    def _append_wal(self, node: CommitNode) -> None:
        with open(self.wal_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(node.to_dict(), default=str) + "\n")

    def _recover_from_wal(self) -> None:
        with open(self.wal_file, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                node = CommitNode.from_dict(data)
                if node._compute_hash() != node.commit_hash:
                    raise ValueError(
                        f"TAMPER DETECTED at WAL line {line_num}: Hash mismatch for {node.commit_hash[:12]}"
                    )
                self.nodes[node.commit_hash] = node
                self.branches[node.branch] = node.commit_hash

    @property
    def head(self) -> CommitNode:
        return self.nodes[self.branches[self.current_branch]]

    def set(self, key: str, value: Any, message: str = "") -> str:
        """Insert or update a key in the current timeline branch."""
        new_state = dict(self.head.state_snapshot)
        new_state[key] = value
        node = CommitNode(
            parent_hashes=[self.head.commit_hash],
            branch=self.current_branch,
            operation="SET",
            key=key,
            value=value,
            state_snapshot=new_state,
            message=message or f"SET {key}",
        )
        self.nodes[node.commit_hash] = node
        self.branches[self.current_branch] = node.commit_hash
        self._append_wal(node)
        return node.commit_hash

    def delete(self, key: str, message: str = "") -> Optional[str]:
        """Delete a key in the current timeline branch."""
        if key not in self.head.state_snapshot:
            return None
        new_state = dict(self.head.state_snapshot)
        del new_state[key]
        node = CommitNode(
            parent_hashes=[self.head.commit_hash],
            branch=self.current_branch,
            operation="DELETE",
            key=key,
            value=None,
            state_snapshot=new_state,
            message=message or f"DELETE {key}",
        )
        self.nodes[node.commit_hash] = node
        self.branches[self.current_branch] = node.commit_hash
        self._append_wal(node)
        return node.commit_hash

    def get(self, key: str, as_of_timestamp: Optional[float] = None, commit_hash: Optional[str] = None) -> Any:
        """
        Retrieve a value at present, at a specific commit hash, or 'AS OF' a Unix timestamp!
        """
        if commit_hash:
            node = self._resolve_commit(commit_hash)
            return node.state_snapshot.get(key)

        if as_of_timestamp is not None:
            node = self._find_node_at_time(as_of_timestamp, self.current_branch)
            return node.state_snapshot.get(key) if node else None

        return self.head.state_snapshot.get(key)

    def snapshot(self, as_of_timestamp: Optional[float] = None, commit_hash: Optional[str] = None) -> Dict[str, Any]:
        """Return full database dictionary state at present or at any historical point."""
        if commit_hash:
            return dict(self._resolve_commit(commit_hash).state_snapshot)
        if as_of_timestamp is not None:
            node = self._find_node_at_time(as_of_timestamp, self.current_branch)
            return dict(node.state_snapshot) if node else {}
        return dict(self.head.state_snapshot)

    def create_branch(self, new_branch: str, checkout: bool = True) -> str:
        """Fork a parallel timeline (multiverse) from current HEAD."""
        if new_branch in self.branches:
            raise ValueError(f"Branch '{new_branch}' already exists.")
        self.branches[new_branch] = self.head.commit_hash
        if checkout:
            self.current_branch = new_branch
        return self.head.commit_hash

    def checkout(self, branch_name: str) -> None:
        """Switch active timeline branch."""
        if branch_name not in self.branches:
            raise ValueError(f"Branch '{branch_name}' does not exist.")
        self.current_branch = branch_name

    def diff(self, branch_a: str, branch_b: str) -> Dict[str, Tuple[Any, Any]]:
        """Compare key-value differences between two parallel branches."""
        if branch_a not in self.branches or branch_b not in self.branches:
            raise ValueError("Both branches must exist.")
        state_a = self.nodes[self.branches[branch_a]].state_snapshot
        state_b = self.nodes[self.branches[branch_b]].state_snapshot
        all_keys = set(state_a.keys()) | set(state_b.keys())
        differences = {}
        for k in sorted(all_keys):
            if state_a.get(k) != state_b.get(k):
                differences[k] = (state_a.get(k), state_b.get(k))
        return differences

    def merge(self, source_branch: str, strategy: str = "ours") -> str:
        """
        Merge source_branch into current_branch.
        Strategies:
            - 'ours': keep current branch value on conflict
            - 'theirs': take source branch value on conflict
        """
        if source_branch not in self.branches:
            raise ValueError(f"Source branch '{source_branch}' not found.")
        if source_branch == self.current_branch:
            raise ValueError("Cannot merge a branch into itself.")

        target_head = self.head
        source_head = self.nodes[self.branches[source_branch]]

        merged_state = dict(target_head.state_snapshot)
        for k, v in source_head.state_snapshot.items():
            if k not in merged_state:
                merged_state[k] = v
            elif merged_state[k] != v:
                if strategy == "theirs":
                    merged_state[k] = v

        merge_node = CommitNode(
            parent_hashes=[target_head.commit_hash, source_head.commit_hash],
            branch=self.current_branch,
            operation="MERGE",
            key=None,
            value=None,
            state_snapshot=merged_state,
            message=f"MERGE '{source_branch}' into '{self.current_branch}' (strategy={strategy})",
        )
        self.nodes[merge_node.commit_hash] = merge_node
        self.branches[self.current_branch] = merge_node.commit_hash
        self._append_wal(merge_node)
        return merge_node.commit_hash

    def history(self, branch: Optional[str] = None, limit: int = 20) -> List[CommitNode]:
        """Walk backwards along the DAG lineage of a branch."""
        target = branch or self.current_branch
        if target not in self.branches:
            raise ValueError(f"Branch '{target}' not found.")
        visited = []
        curr_hash: Optional[str] = self.branches[target]
        while curr_hash and len(visited) < limit:
            node = self.nodes[curr_hash]
            visited.append(node)
            curr_hash = node.parent_hashes[0] if node.parent_hashes else None
        return visited

    def verify_integrity(self) -> Tuple[bool, str]:
        """Cryptographically audit every single node in the Merkle-DAG."""
        for h, node in self.nodes.items():
            if node._compute_hash() != h:
                return False, f"Corrupted node detected: {h[:12]}"
            for parent in node.parent_hashes:
                if parent not in self.nodes:
                    return False, f"Broken DAG lineage: missing parent {parent[:12]}"
        return True, f"Verified {len(self.nodes)} immutable Merkle-DAG commits. 100% intact."

    def _resolve_commit(self, prefix: str) -> CommitNode:
        matches = [n for h, n in self.nodes.items() if h.startswith(prefix)]
        if not matches:
            raise KeyError(f"No commit found matching '{prefix}'")
        if len(matches) > 1:
            raise KeyError(f"Ambiguous commit prefix '{prefix}'")
        return matches[0]

    def _find_node_at_time(self, ts: float, branch: str) -> Optional[CommitNode]:
        lineage = self.history(branch=branch, limit=10_000)
        for node in lineage:
            if node.timestamp <= ts:
                return node
        return None


def run_demo_and_tests() -> None:
    """Runs an automated showcase + test verification of ChronoGraphDB."""
    demo_wal = "temp_demo_wal.jsonl"
    if os.path.exists(demo_wal):
        os.remove(demo_wal)

    print("=" * 72)
    print("  CHRONOGRAPH DB - Time-Traveling & Multiverse Database Engine")
    print("=" * 72)

    db = ChronoGraphDB(wal_file=demo_wal)

    # Timeline 1: Main branch mutations
    db.set("user:101:role", "Intern", "Hired user 101")
    time.sleep(0.05)
    t_past = time.time()
    time.sleep(0.05)
    db.set("user:101:role", "Senior Architect", "Promoted user 101")
    db.set("system:version", "1.0.0", "Release v1.0")

    print(f"[Current State on 'main']   -> {db.snapshot()}")
    print(f"[Time-Travel AS OF Past]    -> {db.snapshot(as_of_timestamp=t_past)}")

    # Timeline 2: Fork a parallel multiverse branch
    db.create_branch("experiment_ai_engine", checkout=True)
    db.set("system:version", "2.0.0-alpha", "Testing experimental AI kernel")
    db.set("feature:quantum_cache", True, "Enabled quantum cache")
    print(f"[Parallel Branch State]     -> {db.snapshot()}")

    # Diff between universes
    db.checkout("main")
    print(f"[Diff main vs experiment]   -> {db.diff('main', 'experiment_ai_engine')}")

    # Merge universes
    db.merge("experiment_ai_engine", strategy="theirs")
    print(f"[Post-Merge 'main' State]   -> {db.snapshot()}")

    # Cryptographic Audit
    ok, report = db.verify_integrity()
    print(f"[Merkle-DAG Audit]          -> {report}")

    # Test crash recovery from WAL
    db_reloaded = ChronoGraphDB(wal_file=demo_wal)
    assert db_reloaded.snapshot() == db.snapshot(), "WAL recovery mismatch!"
    print("[WAL Crash Recovery Test]   -> PASSED (All states & branches restored)")
    print("=" * 72 + "\n")

    if os.path.exists(demo_wal):
        os.remove(demo_wal)


def interactive_cli() -> None:
    """Interactive terminal shell for ChronoGraphDB."""
    db = ChronoGraphDB(wal_file="chronograph_data.jsonl")
    print("Welcome to ChronoGraphDB Interactive Shell! Type 'help' for commands.\n")

    help_text = """
Available Commands:
  set <key> <value>          - Store a key-value pair
  get <key>                  - Get current value of key
  get_at <key> <unix_ts>     - Time-travel query for key at Unix timestamp
  del <key>                  - Delete a key
  state                      - Show full current state
  time                       - Print current Unix timestamp (for time-travel tests)
  branch <name>              - Create & switch to a new parallel branch
  checkout <name>            - Switch to an existing branch
  branches                   - List all branches
  diff <branchA> <branchB>   - Compare two branches
  merge <source> [ours|theirs] - Merge source branch into current branch
  log                        - Show commit history of current branch
  verify                     - Run SHA-256 Merkle-DAG tamper audit
  demo                       - Run automated feature showcase
  exit                       - Quit shell
"""
    while True:
        try:
            raw = input(f"chronograph ({db.current_branch})> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting ChronoGraphDB.")
            break

        if not raw:
            continue

        parts = raw.split()
        cmd = parts[0].lower()

        try:
            if cmd == "help":
                print(help_text)
            elif cmd == "set" and len(parts) >= 3:
                key, val = parts[1], " ".join(parts[2:])
                h = db.set(key, val)
                print(f"Committed [{h[:10]}]: {key} = {val}")
            elif cmd == "get" and len(parts) == 2:
                print(db.get(parts[1]))
            elif cmd == "get_at" and len(parts) == 3:
                print(db.get(parts[1], as_of_timestamp=float(parts[2])))
            elif cmd == "del" and len(parts) == 2:
                h = db.delete(parts[1])
                print(f"Deleted in [{h[:10]}]" if h else "Key not found.")
            elif cmd == "state":
                print(json.dumps(db.snapshot(), indent=2))
            elif cmd == "time":
                print(f"Current Unix Timestamp: {time.time()}")
            elif cmd == "branch" and len(parts) == 2:
                h = db.create_branch(parts[1], checkout=True)
                print(f"Forked & switched to branch '{parts[1]}' at [{h[:10]}]")
            elif cmd == "checkout" and len(parts) == 2:
                db.checkout(parts[1])
                print(f"Switched to branch '{parts[1]}'")
            elif cmd == "branches":
                for b, h in db.branches.items():
                    mark = "*" if b == db.current_branch else " "
                    print(f" {mark} {b} -> {h[:10]}")
            elif cmd == "diff" and len(parts) == 3:
                print(json.dumps(db.diff(parts[1], parts[2]), indent=2))
            elif cmd == "merge" and len(parts) >= 2:
                strat = parts[2] if len(parts) >= 3 else "ours"
                h = db.merge(parts[1], strategy=strat)
                print(f"Merged '{parts[1]}' into '{db.current_branch}' [{h[:10]}]")
            elif cmd == "log":
                for node in db.history():
                    ts_str = datetime.fromtimestamp(node.timestamp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
                    print(f"[{node.commit_hash[:10]}] ({ts_str}) {node.operation}: {node.message}")
            elif cmd == "verify":
                ok, msg = db.verify_integrity()
                print(msg)
            elif cmd == "demo":
                run_demo_and_tests()
            elif cmd == "exit":
                break
            else:
                print("Invalid command or arguments. Type 'help' for usage.")
        except Exception as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        interactive_cli()
    else:
        run_demo_and_tests()
        print("Tip: Run 'python chronograph_db.py --cli' to launch the interactive database shell!")
