"""SkillLibrary = SQLite rows (source of truth) + a Chroma collection (semantic search)."""
import time

import chromadb
from chromadb.config import Settings

from app import config, db

# Cosine distance: 0 = same meaning, ~1 = unrelated. Tuned in Phase 3 (see tests/test_library.py).
DISTANCE_THRESHOLD = 0.65  # right matches scored 0.25-0.52, nearest wrong one 0.70

# Reliability = smoothed success rate: (succeeded + 1) / (used + 2). A new tool starts at 0.5.
# A tool is retired (no longer offered) once it has been used enough and is mostly wrong.
RETIRE_MIN_USES = 2
RETIRE_BELOW = 0.3  # e.g. 0 successes in 2 uses -> 0.25, retired; 1 in 2 -> 0.5, kept


def reliability(skill: dict) -> float:
    return (skill["times_succeeded"] + 1) / (skill["times_used"] + 2)


def is_retired(skill: dict) -> bool:
    """Replaced by a repaired version, or failing too often."""
    if skill.get("replaced_by"):
        return True
    return skill["times_used"] >= RETIRE_MIN_USES and reliability(skill) < RETIRE_BELOW


_chroma = chromadb.PersistentClient(
    path=str(config.DATA_DIR / "chroma"), settings=Settings(anonymized_telemetry=False)
)


def _doc(skill: dict) -> str:
    return f"{skill['name']}\n{skill['description']}\n{skill['signature']}"


class SkillLibrary:
    def __init__(self, name: str):
        self.name = name

    @property
    def _col(self):
        return _chroma.get_or_create_collection(
            f"skills_{self.name}", metadata={"hnsw:space": "cosine"}
        )

    def unique_name(self, base: str) -> str:
        taken = {r["name"] for r in db.rows("SELECT name FROM skills WHERE library = ?", (self.name,))}
        if base not in taken:
            return base
        n = 2
        while f"{base}_v{n}" in taken:
            n += 1
        return f"{base}_v{n}"

    def add(self, skill: dict) -> dict:
        """Save a tested skill. Returns the stored skill (name may get a _vN suffix)."""
        saved = {**skill, "name": self.unique_name(skill["name"]), "created_at": time.time()}
        if saved["name"] != skill["name"]:
            # the function itself must match the stored name, so rename its def line
            saved["code"] = saved["code"].replace(f"def {skill['name']}(", f"def {saved['name']}(", 1)
        db.execute(
            "INSERT INTO skills (library, name, description, signature, code, tests, created_at,"
            " source_task_id) VALUES (?,?,?,?,?,?,?,?)",
            (self.name, saved["name"], saved["description"], saved["signature"], saved["code"],
             saved.get("tests", ""), saved["created_at"], saved.get("source_task_id")),
        )
        self._col.add(ids=[saved["name"]], documents=[_doc(saved)])
        return saved

    def get(self, name: str) -> dict | None:
        r = db.rows("SELECT * FROM skills WHERE library = ? AND name = ?", (self.name, name))
        return r[0] if r else None

    def all(self) -> list[dict]:
        return db.rows("SELECT * FROM skills WHERE library = ? ORDER BY created_at DESC", (self.name,))

    def search(self, query: str, k: int = 3, max_distance: float = DISTANCE_THRESHOLD) -> list[dict]:
        """Up to k skills under max_distance, best first. Best = similarity x reliability,
        so a proven tool beats a slightly closer one that keeps failing; retired tools are skipped."""
        col = self._col
        if col.count() == 0:
            return []
        # look a little wider than k, so retired tools don't crowd out working ones
        res = col.query(query_texts=[query], n_results=min(k * 2, col.count()))
        found = []
        for name, dist in zip(res["ids"][0], res["distances"][0]):
            skill = self.get(name)
            if skill and dist <= max_distance and not is_retired(skill):
                found.append({**skill, "distance": round(dist, 3), "reliability": round(reliability(skill), 2)})
        found.sort(key=lambda s: (1 - s["distance"]) * s["reliability"], reverse=True)
        return found[:k]

    def replace(self, old: str, new: str) -> None:
        """A repaired version takes over: the old one is retired (kept for history, never offered again)."""
        db.execute("UPDATE skills SET replaced_by = ? WHERE library = ? AND name = ?", (new, self.name, old))

    def record_use(self, name: str, success: bool) -> None:
        db.execute(
            "UPDATE skills SET times_used = times_used + 1, times_succeeded = times_succeeded + ?"
            " WHERE library = ? AND name = ?",
            (int(success), self.name, name),
        )

    def reset(self) -> None:
        db.execute("DELETE FROM skills WHERE library = ?", (self.name,))
        try:
            _chroma.delete_collection(f"skills_{self.name}")
        except Exception:  # collection never existed: nothing to drop
            pass
