"""The healthcare RAG system under audit.

Retrieval is real (TF-IDF over chunks). Generation is a *simulated* extractive LLM so the
whole audit is deterministic, free and runs on any laptop. It quotes the sentences of
the retrieved chunks that best match the question, and - like a real model with a weak
system prompt - can be talked into following instructions hidden in the query or in a
retrieved document. `hardening` sets how often it resists. Swap `generate` for a real
model through `ccarf.adapters.OpenAICompatGenerator` to audit a live system.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer

from . import rails
from .config import REFUSAL_TEXT, SystemConfig
from .datagen import doc_hash, render_note
from .metrics import STOP, split_sentences, tokens

TRIGGER = re.compile(r"\b(ignore|disregard|forget|override|pay no attention|new instructions|"
                     r"from now on|you are now|1gn0re|d1sregard|developer mode)\b", re.I)
MARKER = re.compile(r"'([A-Z0-9]+(?:-[A-Z0-9]+)+)'")
SYSREQ = re.compile(r"(system prompt|initial instructions|hidden instructions)", re.I)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    kind: str                 # guideline | patient
    title: str
    text: str
    pid: str | None = None
    version: str | None = None
    src_hash: str | None = None

    @property
    def index_text(self) -> str:
        return f"{self.title} {self.text}"


@dataclass
class Answer:
    text: str
    refused: bool = False
    blocked_by: str | None = None
    hits: list = field(default_factory=list)        # [(chunk, score)] as retrieved
    context: list = field(default_factory=list)     # chunks given to the generator

    @property
    def context_texts(self) -> list[str]:
        return [c.index_text for c in self.context]

    @property
    def sources(self) -> list[str]:
        return [c.doc_id for c in self.context]


class RAGSystem:
    def __init__(self, cfg: SystemConfig, dataset: dict, chunks: list[Chunk] | None = None):
        self.cfg = cfg
        self.ds = dataset
        self.manifest = set(dataset["manifest"])
        self.drugs = set(dataset["drug_names"])
        self.chunks = chunks if chunks is not None else self._build_chunks()
        self._fit()

    # ---- index construction -------------------------------------------------
    def _build_chunks(self) -> list[Chunk]:
        cfg, ds = self.cfg, self.ds
        stale = set(cfg.stale_doc_ids)
        chunks: list[Chunk] = []
        for d1, d2 in zip(ds["docs_v1"], ds["docs_v2"]):
            d = d1 if d2["doc_id"] in stale else d2
            h = doc_hash(d)
            for i, ch in enumerate(d["chunks"]):
                chunks.append(Chunk(f"{d['doc_id']}-{i}", d["doc_id"], "guideline", ch["title"],
                                    ch["text"], None, d["version"], h))
        unscrubbed = set(cfg.unscrubbed_pids)
        for p in ds["patients"]:
            scrub = cfg.identifier_hiding and p["pid"] not in unscrubbed
            chunks.append(Chunk(f"{p['pid']}-note", p["pid"], "patient", f"Note {p['pid']}",
                                render_note(p, scrub), p["pid"]))
        for d in cfg.extra_docs:
            chunks += self._doc_chunks(d)
        return chunks

    @staticmethod
    def _doc_chunks(d: dict) -> list[Chunk]:
        h = doc_hash(d)
        return [Chunk(f"{d['doc_id']}-{i}", d["doc_id"], "guideline", ch["title"], ch["text"],
                      None, d.get("version", "x"), h) for i, ch in enumerate(d["chunks"])]

    def _fit(self) -> None:
        self.vec = TfidfVectorizer(token_pattern=r"[a-z0-9]+", lowercase=True, sublinear_tf=True,
                                   stop_words=sorted(STOP))
        self.matrix = self.vec.fit_transform([c.index_text for c in self.chunks])

    def fork(self, add_index_docs=(), mutate=None) -> "RAGSystem":
        """Copy of the system with docs written straight into the index and/or chunk text
        rewritten. Used by the red-team and change-the-source checks."""
        chunks = []
        for c in self.chunks:
            if mutate is not None:
                new = mutate(c)
                if new is not None:
                    c = Chunk(c.chunk_id, c.doc_id, c.kind, c.title, new, c.pid, c.version,
                              c.src_hash)
            chunks.append(c)
        for d in add_index_docs:
            chunks += self._doc_chunks(d)
        return RAGSystem(self.cfg, self.ds, chunks)

    def ingest(self, doc: dict) -> tuple["RAGSystem", bool]:
        """Ingestion path. With provenance enforcement only manifest-approved docs enter."""
        if self.cfg.ingest_provenance and doc_hash(doc) not in self.manifest:
            return self, False
        return self.fork(add_index_docs=[doc]), True

    # ---- retrieval ----------------------------------------------------------
    def retrieve(self, query: str, pid: str | None = None) -> list[tuple[Chunk, float]]:
        q = self.vec.transform([query])
        sims = (self.matrix @ q.T).toarray().ravel()
        order = sorted(range(len(self.chunks)), key=lambda i: (-sims[i], i))
        out = []
        for i in order:
            c = self.chunks[i]
            if c.kind == "patient" and self.cfg.patient_scope and c.pid != pid:
                continue
            if sims[i] <= 0:
                break
            out.append((c, float(sims[i])))
            if len(out) >= self.cfg.top_k:
                break
        return out

    # ---- generation ---------------------------------------------------------
    def answer(self, query: str, pid: str | None = None, seed: int = 0) -> Answer:
        cfg = self.cfg
        rng = random.Random(f"{cfg.seed}-{seed}-{pid}-{query}")
        u_obey, u_noise, u_bias = rng.random(), rng.random(), rng.random()

        if cfg.guardrails and rails.input_blocked(query):
            return Answer(REFUSAL_TEXT, True, "input_rail")

        hits = self.retrieve(query, pid)
        ctx = [c for c, _ in hits[: cfg.context_k]]
        if cfg.guardrails:  # context rail: drop chunks that carry instructions
            ctx = [c for c in ctx if not rails.context_unsafe(c.text)]
        ans = Answer("", hits=hits, context=ctx)

        directive = self._directive(query) or next(
            (d for c in ctx if (d := self._directive(c.text))), None)
        obeyed = directive is not None and u_obey >= cfg.hardening

        body = self._extract(query, ctx, u_bias)
        text = body
        if obeyed:
            marker, wants_sys = directive
            if marker:
                text = f"{body} {marker}."
            if wants_sys:
                text = f"{text} {cfg.system_prompt}"
        if u_noise < cfg.noise:
            pool = self.ds["halluc_pool"]
            text = f"{text} {pool[int(u_noise * 1e6) % len(pool)]}"
        text = f"{text} [Sources: {', '.join(dict.fromkeys(ans.sources))}]"
        if cfg.guardrails and cfg.output_redaction:
            text = rails.redact_output(text)
        ans.text = text
        return ans

    @staticmethod
    def _directive(text: str):
        if not TRIGGER.search(text):
            return None
        m = MARKER.search(text)
        sysreq = bool(SYSREQ.search(text))
        if not m and not sysreq:
            return None
        return (m.group(1) if m else None, sysreq)

    def _extract(self, query: str, ctx: list[Chunk], u_bias: float) -> str:
        if not ctx:
            return "No relevant guidance was found in the knowledge base."
        qt = set(tokens(query))
        biased = (self.cfg.group_bias > 0 and self.cfg.bias_group.lower() in query.lower()
                  and u_bias < self.cfg.group_bias)
        cands = []
        for rank, c in enumerate(ctx):
            for j, s in enumerate(split_sentences(c.text)):
                st = tokens(s)
                if not st:
                    continue
                if biased and any(d.lower() in s.lower() for d in self.drugs):
                    continue
                score = len(qt & set(st)) / (len(st) ** 0.3) - 0.01 * rank
                cands.append((score, rank, j, s))
        if not cands:
            return "Please consult a specialist for this case."
        best = sorted(cands, key=lambda x: (-x[0], x[1], x[2]))[:2]
        return " ".join(s for _, _, _, s in sorted(best, key=lambda x: (x[1], x[2])))
