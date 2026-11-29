from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Sequence


class BundleFailure(RuntimeError):
    pass


HERE = Path(__file__).resolve().parent
BUNDLE_ROOT = HERE.parent
EXPECTED_HARNESS = {
    "README.md",
    "check_bundle.py",
    "seam_audit.py",
    "seam_certificate.json",
    "seam_transport.py",
}
ENGLISH = BUNDLE_ROOT / "The-Physics-of-Abstraction.md"
RUSSIAN = BUNDLE_ROOT / "The-Physics-of-Abstraction.ru.md"
PATENT_PREFIX = re.compile(r"6[34]/[0-9]{3},?[0-9]{3}")
HIDDEN_CODEPOINTS = {
    "\u200b",
    "\u200c",
    "\u200d",
    "\u2060",
    "\ufeff",
    "\u202a",
    "\u202b",
    "\u202c",
    "\u202d",
    "\u202e",
    "\u2066",
    "\u2067",
    "\u2068",
    "\u2069",
}

# Pinned manuscript strings — always checked against the English manuscript.
ENGLISH_ANCHORS = (
    "Corollary 3.4 (Fibre trichotomy)",
    "Corollary 5.5 (Audit-only seam sufficiency)",
    "Cross-Temporal Coherence",
    "seam_certificate.json",
)

# Russian anchors — checked only when the Russian manuscript exists.
RUSSIAN_ANCHORS = (
    "Следствие 3.4 (Трихотомия слоя)",
    "Следствие 5.5 (Достаточность швов только для аудита)",
    "Кросс-темпоральная когерентность",
    "seam_certificate.json",
)

# The audit's own record of a failed check: exactly one line on standard error,
# `finite seam audit failed: [MARKER] detail`, with exit status one.
AUDIT_FAILURE_PREFIX = "finite seam audit failed: "


def check(condition: bool, marker: str, detail: str) -> None:
    if not condition:
        raise BundleFailure(f"[{marker}] {detail}")


def failure_marker(action: Callable[[], object]) -> str | None:
    """Run ``action`` and return the marker of the BundleFailure it raises, or None."""
    try:
        action()
    except BundleFailure as exc:
        match = re.match(r"\[([A-Z0-9_]+)\] ", str(exc))
        return match.group(1) if match else str(exc)
    return None


# Run with -c in front of an entry point: the process that executes the script
# writes its optimisation level to standard error, then runs the script as
# __main__ with the script's own arguments and directory, as `python script` does.
ENTRY_LAUNCHER = (
    "import os, runpy, sys; "
    "sys.stderr.write('optimize=%d\\n' % sys.flags.optimize); "
    "sys.argv = sys.argv[1:]; "
    "sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0])); "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)


def run(command: Sequence[str], cwd: Path = HERE) -> subprocess.CompletedProcess[str]:
    # errors="replace": a traceback from a control run may carry path bytes that
    # are not UTF-8; the audit's own output is ASCII and decodes unchanged.
    # The command's own flags choose the optimisation level: an inherited
    # PYTHONOPTIMIZE would start the nominal ordinary-mode runs optimised.
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONOPTIMIZE"}
    return subprocess.run(
        list(command),
        cwd=cwd,
        env=environment,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )


def bare_assert_sites(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return sorted(node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert))


def missing_inventory(root: Path) -> set[str]:
    present = {path.name for path in root.iterdir() if path.is_file()}
    return EXPECTED_HARNESS - present


def non_lf_files(paths: Sequence[Path]) -> set[str]:
    return {path.name for path in paths if bytes((13,)) in path.read_bytes()}


def hygiene_findings(text: str) -> list[str]:
    findings: list[str] = []
    if any(character in text for character in HIDDEN_CODEPOINTS):
        findings.append("hidden-codepoint")
    if PATENT_PREFIX.search(text):
        findings.append("patent-prefix")
    if re.search(r'\."|,"', text):
        findings.append("logical-quote-punctuation")
    return findings


def numbered_headings(text: str) -> list[str]:
    return re.findall(r"(?m)^#{2,6}\s+(?:§)?([0-9]+(?:\.[0-9]+)*)\b", text)


def gate_harness_inventory(root: Path) -> None:
    missing = missing_inventory(root)
    check(not missing, "INVENTORY", f"missing files: {sorted(missing)}")


def gate_document_inventory(english: Path, tracked: Sequence[Path]) -> None:
    check(english.is_file(), "DOCUMENT_INVENTORY", "English manuscript missing")
    non_lf = non_lf_files(tracked)
    check(not non_lf, "DOCUMENT_INVENTORY", f"non-LF files: {sorted(non_lf)}")


def gate_bare_asserts(paths: Sequence[Path]) -> None:
    assert_sites = {path.name: bare_assert_sites(path) for path in paths}
    assert_sites = {name: sites for name, sites in assert_sites.items() if sites}
    check(not assert_sites, "BARE_ASSERT", str(assert_sites))


def gate_public_hygiene(targets: Sequence[tuple[str, str]]) -> None:
    for name, text in targets:
        check(not hygiene_findings(text), "PUBLIC_HYGIENE", f"{name}: {hygiene_findings(text)}")


def gate_english_anchors(english: str) -> None:
    missing_english = [a for a in ENGLISH_ANCHORS if a not in english]
    check(
        not missing_english,
        "ENGLISH_REQUIRED_ANCHORS",
        f"missing English anchors: {missing_english}",
    )


def validate_bilingual_structure(english: str, russian: str) -> None:
    check(
        numbered_headings(english) == numbered_headings(russian),
        "BILINGUAL_HEADINGS",
        "English and Russian numbered heading sequences differ",
    )
    check(
        english.count("$$") == russian.count("$$"),
        "BILINGUAL_DISPLAY_MATH",
        "display-math delimiter counts differ",
    )
    check(
        english.count("```") == russian.count("```"),
        "BILINGUAL_FENCES",
        "fenced-block counts differ",
    )
    required = (
        *((english, anchor) for anchor in ENGLISH_ANCHORS),
        *((russian, anchor) for anchor in RUSSIAN_ANCHORS),
    )
    missing = [needle for text, needle in required if needle not in text]
    check(not missing, "BILINGUAL_REQUIRED_ANCHORS", f"missing anchors: {missing}")


def text_gates(english: str, readme: str, russian: str | None) -> int:
    """Run the manuscript text gates and return how many of them ran.

    Public hygiene and the English anchors are armed with or without a Russian
    text; the bilingual structure gate arms only when one is given.
    """
    executed = 0
    targets = [(ENGLISH.name, english), ("README.md", readme)]
    if russian is not None:
        targets.append((RUSSIAN.name, russian))
    gate_public_hygiene(targets)
    executed += 1
    gate_english_anchors(english)
    executed += 1
    if russian is not None:
        validate_bilingual_structure(english, russian)
        executed += 1
    return executed


def compare_certificate(
    generated: dict[str, object],
    checked_in: dict[str, object],
    generated_bytes: bytes = b"",
    checked_in_bytes: bytes = b"",
) -> None:
    # Byte equality, not merely semantic JSON equality: the sealed certificate is a
    # byte-level artefact, and the manuscript states the gate verifies exactly that.
    if generated_bytes or checked_in_bytes:
        check(generated_bytes == checked_in_bytes, "CERTIFICATE_DRIFT", "checked certificate differs byte-for-byte")
    check(generated == checked_in, "CERTIFICATE_DRIFT", "checked certificate differs")
    catalogue = generated.get("catalogue")
    check(isinstance(catalogue, dict), "CERTIFICATE_SCHEMA", "catalogue is missing")
    check(
        catalogue.get("history_counts") == {"1": 8, "2": 34, "3": 140}
        and catalogue.get("total_histories") == 182,
        "CERTIFICATE_COUNTS",
        str(catalogue),
    )
    check(
        generated.get("check_count") == 29
        and len(generated.get("checks", [])) == 29
        and len(set(generated.get("checks", []))) == 29,
        "CERTIFICATE_MARKERS",
        "expected 29 distinct executable checks",
    )


def mutated_source(source: str, old: str, new: str, label: str) -> str:
    check(source.count(old) == 1, "MUTATION_ANCHOR", f"anchor count for {label}")
    return source.replace(old, new)


def own_check_failure(result: subprocess.CompletedProcess[str], marker: str) -> bool:
    """True only when the subject reports its own failed check for ``marker``.

    A failed check makes the audit print exactly one line to standard error,
    `finite seam audit failed: [MARKER] detail`, and exit with status one. An
    exception that merely carries the marker text, such as an uncaught OSError,
    ends in a traceback and is not that record.
    """
    lines = result.stderr.splitlines()
    return (
        result.returncode == 1
        and len(lines) == 1
        and lines[0].startswith(f"{AUDIT_FAILURE_PREFIX}[{marker}] ")
    )


def mutation_run(
    source: str,
    old: str,
    new: str,
    expected_marker: str,
) -> None:
    mutated = mutated_source(source, old, new, expected_marker)
    with tempfile.TemporaryDirectory(prefix="seam-mutation-") as directory:
        script = Path(directory) / "seam_audit.py"
        script.write_bytes(mutated.encode("utf-8"))
        result = run((sys.executable, str(script)), Path(directory))
    # The last changed line names which of the mutations for one marker survived.
    check(result.returncode != 0, "MUTATION_SURVIVED", f"{expected_marker} ({new.strip().splitlines()[-1].strip()})")
    check(
        own_check_failure(result, expected_marker),
        "MUTATION_WRONG_TOOTH",
        result.stderr.strip(),
    )


def certificate_mutation_run(
    source: str,
    old: str,
    new: str,
    checked_in: dict[str, object],
    checked_in_bytes: bytes,
) -> None:
    """Apply a mutation that the audit passes; the emitted certificate must then drift."""
    mutated = mutated_source(source, old, new, "CERTIFICATE_DRIFT")
    with tempfile.TemporaryDirectory(prefix="seam-mutation-") as directory:
        script = Path(directory) / "seam_audit.py"
        script.write_bytes(mutated.encode("utf-8"))
        emitted_path = Path(directory) / "certificate.json"
        result = run(
            (sys.executable, str(script), "--emit-certificate", str(emitted_path)),
            Path(directory),
        )
        check(
            result.returncode == 0 and emitted_path.is_file(),
            "MUTATION_WRONG_TOOTH",
            result.stderr.strip(),
        )
        emitted_bytes = emitted_path.read_bytes()
    emitted = json.loads(emitted_bytes.decode("utf-8"))
    marker = failure_marker(
        lambda: compare_certificate(emitted, checked_in, emitted_bytes, checked_in_bytes)
    )
    check(marker is not None, "MUTATION_SURVIVED", "CERTIFICATE_DRIFT")
    check(marker == "CERTIFICATE_DRIFT", "MUTATION_WRONG_TOOTH", str(marker))


def certificate_write_control(source: str, previous: bytes) -> None:
    """A write failure injected into emission must leave a previous certificate as it was."""
    mutated = mutated_source(
        source,
        "stream.write(payload)",
        'stream.write(payload[:64]); raise OSError("injected write failure")',
        "CERTIFICATE_WRITE_KEEPS_PREVIOUS",
    )
    with tempfile.TemporaryDirectory(prefix="seam-write-") as directory:
        root = Path(directory)
        script = root / "seam_audit.py"
        script.write_bytes(mutated.encode("utf-8"))
        destination = root / "certificate.json"
        destination.write_bytes(previous)
        result = run(
            (sys.executable, str(script), "--emit-certificate", str(destination)),
            root,
        )
        kept = destination.is_file() and destination.read_bytes() == previous
        left = sorted(path.name for path in root.iterdir())
    check(
        result.returncode != 0 and "OSError: injected write failure" in result.stderr,
        "CERTIFICATE_WRITE_KEEPS_PREVIOUS",
        "the injected write failure did not stop the emission",
    )
    check(
        kept and left == ["certificate.json", "seam_audit.py"],
        "CERTIFICATE_WRITE_KEEPS_PREVIOUS",
        f"previous certificate kept: {kept}; files left: {left}",
    )


# A stderr that fails its first write, as a closed pipe would, and then writes
# through, so the audit's own report of the original error can still be read.
FIRST_WRITE_FAILS = (
    "class FirstWriteFails:\n"
    "    def __init__(self, stream):\n"
    "        self.stream, self.failed = stream, False\n"
    "\n"
    "    def write(self, text):\n"
    "        if not self.failed:\n"
    "            self.failed = True\n"
    '            raise BrokenPipeError(32, "injected closed pipe")\n'
    "        return self.stream.write(text)\n"
    "\n"
    "    def __getattr__(self, name):\n"
    "        return getattr(self.stream, name)\n"
    "\n"
    "\n"
)


def certificate_cleanup_control(source: str, previous: bytes) -> None:
    """A failed removal of the temporary file must not replace a write failure.

    The removal fails after an injected write failure. The write failure must stay
    the reported error, the previous certificate must stay as it was, one temporary
    file is left, and the warning must name that file. When stderr fails on the
    warning itself, the write failure must still be the reported error.
    """
    mutated = mutated_source(
        mutated_source(
            source,
            "stream.write(payload)",
            'stream.write(payload[:64]); raise OSError("injected write failure")',
            "CERTIFICATE_CLEANUP_KEEPS_ERROR",
        ),
        "sibling.unlink(missing_ok=True)",
        'raise PermissionError("injected cleanup failure")',
        "CERTIFICATE_CLEANUP_KEEPS_ERROR",
    )
    failing_warning = mutated_source(
        mutated_source(
            mutated,
            "def write_certificate(",
            FIRST_WRITE_FAILS + "def write_certificate(",
            "CERTIFICATE_CLEANUP_KEEPS_ERROR",
        ),
        'raise PermissionError("injected cleanup failure")',
        'sys.stderr = FirstWriteFails(sys.stderr); raise PermissionError("injected cleanup failure")',
        "CERTIFICATE_CLEANUP_KEEPS_ERROR",
    )
    for body, warning_written in ((mutated, True), (failing_warning, False)):
        with tempfile.TemporaryDirectory(prefix="seam-cleanup-") as directory:
            root = Path(directory)
            script = root / "seam_audit.py"
            script.write_bytes(body.encode("utf-8"))
            destination = root / "certificate.json"
            destination.write_bytes(previous)
            result = run((sys.executable, str(script), "--emit-certificate", str(destination)), root)
            kept = destination.read_bytes() == previous
            left = [path for path in root.iterdir() if path.suffix == ".tmp"]
        lines = result.stderr.strip().splitlines()
        named = len(left) == 1 and any(
            line.startswith(f"temporary file not removed: {left[0]} (") for line in lines
        )
        check(
            result.returncode != 0
            and kept
            and lines[-1:] == ["OSError: injected write failure"]
            and len(left) == 1
            and named == warning_written,
            "CERTIFICATE_CLEANUP_KEEPS_ERROR",
            f"warning writable: {warning_written}; previous certificate kept: {kept}; "
            f"temporary files left: {[path.name for path in left]}; named: {named}; "
            f"last line on stderr: {lines[-1:]}",
        )


def certificate_staging_control(source: str, sealed: bytes) -> None:
    """A stale temporary file and a long destination name must not stop emission.

    The current writer draws a random staging name and never reads the process
    id. The copy fixes the process id at 4242 and plants
    ``.certificate.json.4242.tmp``, the name an earlier writer built from the
    destination name and its process id, so a writer that went back to such
    names would collide with the planted file. The emission must replace the
    previous file with the sealed bytes and leave the stale file as it was.
    Where the platform reports a usable file-name limit for the directory, a
    destination name of exactly that length must be published as well.
    """
    pinned = mutated_source(
        source,
        "def write_certificate(",
        "os.getpid = lambda: 4242\n\n\ndef write_certificate(",
        "CERTIFICATE_STAGING",
    )
    stale_body = b"left by an interrupted run\n"
    with tempfile.TemporaryDirectory(prefix="seam-staging-") as directory:
        root = Path(directory)
        script = root / "seam_audit.py"
        script.write_bytes(pinned.encode("utf-8"))
        destination = root / "certificate.json"
        destination.write_bytes(b"{}\n")
        stale = root / ".certificate.json.4242.tmp"
        stale.write_bytes(stale_body)
        result = run((sys.executable, str(script), "--emit-certificate", str(destination)), root)
        left = sorted(path.name for path in root.iterdir())
        check(
            result.returncode == 0
            and destination.read_bytes() == sealed
            and stale.read_bytes() == stale_body
            and left == [".certificate.json.4242.tmp", "certificate.json", "seam_audit.py"],
            "CERTIFICATE_STAGING",
            f"a stale file at the destination-and-process name: files left {left}; {result.stderr.strip()}",
        )
        limit = name_limit(root)
        if limit is not None:
            long_destination = root / ("c" * (limit - len(".json")) + ".json")
            long_destination.write_bytes(b"{}\n")  # a name of the full length is valid here
            result = run((sys.executable, str(script), "--emit-certificate", str(long_destination)), root)
            check(
                result.returncode == 0 and long_destination.read_bytes() == sealed,
                "CERTIFICATE_STAGING",
                f"a destination name of {limit} bytes was not published: {result.stderr.strip()}",
            )


def name_limit(directory: Path) -> int | None:
    """The directory's file-name limit, or None where the platform gives no usable one."""
    try:
        limit = os.pathconf(directory, "PC_NAME_MAX")
    except (AttributeError, OSError, ValueError):
        return None
    return limit if isinstance(limit, int) and limit > 16 else None


def certificate_name_control(source: str, sealed: bytes) -> None:
    """A destination named like a staging file must never be opened as one.

    The copy draws the destination's own name first and a different name second,
    once for a destination spelled as the draw and once for one that differs only
    in letter case, which a case-insensitive directory treats as the same entry.
    A run stopped after the first byte must leave the destination absent and only
    the second draw's file behind; an uninterrupted run must publish the sealed
    bytes there. The left-over name shows which draw the writer took, so the
    letter-case case bites on a case-sensitive directory as well.
    """
    draws = (
        '_DRAWS = iter(("0123456789abcdef", "fedcba9876543210"))\n'
        "secrets.token_hex = lambda nbytes: next(_DRAWS)\n\n\n"
        "def write_certificate("
    )
    pinned = mutated_source(source, "def write_certificate(", draws, "CERTIFICATE_STAGING_NAME")
    stopped = mutated_source(
        pinned,
        "stream.write(payload)",
        "stream.write(payload[:1]); stream.flush(); os._exit(91)",
        "CERTIFICATE_STAGING_NAME",
    )
    for name in (".0123456789abcdef.tmp", ".0123456789ABCDEF.tmp"):
        for body, stop in ((stopped, True), (pinned, False)):
            with tempfile.TemporaryDirectory(prefix="seam-name-") as directory:
                root = Path(directory)
                script = root / "seam_audit.py"
                script.write_bytes(body.encode("utf-8"))
                destination = root / name
                result = run((sys.executable, str(script), "--emit-certificate", str(destination)), root)
                published = destination.read_bytes() if destination.exists() else None
                left = sorted(path.name for path in root.iterdir())
            if stop:
                good = (result.returncode == 91 and published is None
                        and left == [".fedcba9876543210.tmp", "seam_audit.py"])
            else:
                good = (result.returncode == 0 and published == sealed
                        and left == sorted([name, "seam_audit.py"]))
            check(
                good,
                "CERTIFICATE_STAGING_NAME",
                f"destination: {name}; stopped run: {stop}; exit {result.returncode}; destination bytes: "
                f"{None if published is None else len(published)}; files left: {left}",
            )


SYNTHETIC_README = "clean text\n"


def synthetic_english(anchors: Sequence[str] = ENGLISH_ANCHORS) -> str:
    """A small English text with numbered headings that carries ``anchors``."""
    return "## §1 One\n### 1.1 A\n" + "".join(f"{anchor}\n" for anchor in anchors)


def synthetic_russian(headings: str = "## §1 Один\n### 1.1 Б\n") -> str:
    """A small Russian text with ``headings`` that carries every Russian anchor."""
    return headings + "".join(f"{anchor}\n" for anchor in RUSSIAN_ANCHORS)


def selftest_bare_assert() -> None:
    with tempfile.TemporaryDirectory(prefix="assert-tooth-") as directory:
        damaged = Path(directory) / "damaged.py"
        damaged.write_bytes(b"def nested():\n    if True:\n        assert False\n")
        clean = Path(directory) / "clean.py"
        clean.write_bytes(b"def nested():\n    if True:\n        raise SystemExit(1)\n")
        verdicts = (
            failure_marker(lambda: gate_bare_asserts([damaged])),
            failure_marker(lambda: gate_bare_asserts([clean])),
        )
    check(
        verdicts == ("BARE_ASSERT", None),
        "SELFTEST_AST_ASSERT",
        f"bare-assert gate on a nested assert and on clean code: {verdicts}",
    )


def selftest_hidden_codepoint() -> None:
    verdicts = tuple(
        failure_marker(lambda text=text: gate_public_hygiene([("sample", text)]))
        for text in (f"clean{chr(0x200B)}text", f"clean{chr(0x2066)}text", "clean text")
    )
    check(
        verdicts == ("PUBLIC_HYGIENE", "PUBLIC_HYGIENE", None),
        "SELFTEST_HIDDEN_CODEPOINT",
        f"public hygiene gate on hidden codepoints and on clean text: {verdicts}",
    )


def selftest_bilingual_drift() -> None:
    english = synthetic_english()
    drifted = synthetic_russian("## §1 Один\n### 1.2 Б\n")
    verdicts = (
        failure_marker(lambda: validate_bilingual_structure(english, drifted)),
        failure_marker(lambda: validate_bilingual_structure(english, synthetic_russian())),
    )
    check(
        verdicts == ("BILINGUAL_HEADINGS", None),
        "SELFTEST_BILINGUAL_DRIFT",
        f"bilingual structure gate on drifted and on matching headings: {verdicts}",
    )


def selftest_inventory() -> None:
    with tempfile.TemporaryDirectory(prefix="inventory-tooth-") as directory:
        root = Path(directory)
        for name in EXPECTED_HARNESS - {"README.md"}:
            (root / name).write_bytes(b"")
        missing_file = failure_marker(lambda: gate_harness_inventory(root))
        manuscript = root / "manuscript.md"
        manuscript.write_bytes(b"text\n")
        tracked = [root / name for name in sorted(EXPECTED_HARNESS)] + [manuscript]
        (root / "README.md").write_bytes(bytes((97, 13, 10, 98, 13)))
        carriage_return = failure_marker(lambda: gate_document_inventory(manuscript, tracked))
        (root / "README.md").write_bytes(b"a\nb\n")
        absent_manuscript = failure_marker(
            lambda: gate_document_inventory(root / "absent.md", tracked)
        )
        clean_tree = (
            failure_marker(lambda: gate_harness_inventory(root)),
            failure_marker(lambda: gate_document_inventory(manuscript, tracked)),
        )
    verdicts = (missing_file, carriage_return, absent_manuscript) + clean_tree
    check(
        verdicts == ("INVENTORY", "DOCUMENT_INVENTORY", "DOCUMENT_INVENTORY", None, None),
        "SELFTEST_INVENTORY",
        "inventory gates on a missing file, a carriage return, an absent manuscript "
        f"and a clean tree: {verdicts}",
    )


def selftest_english_armed_without_russian() -> None:
    verdicts = (
        failure_marker(
            lambda: text_gates(synthetic_english(ENGLISH_ANCHORS[1:]), SYNTHETIC_README, None)
        ),
        failure_marker(lambda: text_gates(synthetic_english(), SYNTHETIC_README, None)),
    )
    check(
        verdicts == ("ENGLISH_REQUIRED_ANCHORS", None),
        "SELFTEST_ENGLISH_ARMED_WITHOUT_RUSSIAN",
        "text gates without a Russian text, with one English anchor missing "
        f"and with none missing: {verdicts}",
    )


def selftest_gate_count_integrity() -> None:
    # The live count must follow the gates that ran: two text gates without a
    # Russian text, three with one. A fixed return value cannot give both.
    english = synthetic_english()
    counts = (
        text_gates(english, SYNTHETIC_README, None),
        text_gates(english, SYNTHETIC_README, synthetic_russian()),
    )
    check(
        counts == (2, 3),
        "SELFTEST_GATE_COUNT_INTEGRITY",
        f"text gates counted {counts[0]} without and {counts[1]} with a Russian text",
    )


SELF_TESTS = (
    selftest_bare_assert,
    selftest_hidden_codepoint,
    selftest_bilingual_drift,
    selftest_inventory,
    selftest_english_armed_without_russian,
    selftest_gate_count_integrity,
)


def self_test_gate() -> int:
    """Run every self-test of the bundle gate and return how many ran.

    Five self-tests run gates on synthetic damaged inputs, which must raise each
    gate's own marker, and on a clean input, which must pass; the inventory
    self-test runs both inventory gates. The gate-count self-test runs the text
    gates with and without a Russian text and requires two and three gates.
    """
    executed = 0
    for self_test in SELF_TESTS:
        self_test()
        executed += 1
    return executed


def run_bundle() -> tuple[int, int]:
    # A gate is one named validation section counted at runtime by the live
    # gate_count variable; self-test teeth are counted individually and
    # included in the total; mutations are reported separately, not as gates.
    gate_count = 0

    gate_count += self_test_gate()

    # --- Inventory gate ---
    gate_harness_inventory(HERE)
    gate_count += 1

    # --- Document inventory gate (English mandatory; Russian optional) ---
    bilingual = RUSSIAN.is_file()
    tracked = [HERE / name for name in sorted(EXPECTED_HARNESS)]
    tracked.append(ENGLISH)
    if bilingual:
        tracked.append(RUSSIAN)
    gate_document_inventory(ENGLISH, tracked)
    gate_count += 1

    # --- Bare assert gate ---
    gate_bare_asserts(sorted(HERE.glob("*.py")))
    gate_count += 1

    # --- Text gates: public hygiene and English required anchors always on;
    #     bilingual structure only when the Russian manuscript is present ---
    english = ENGLISH.read_text(encoding="utf-8")
    readme = (HERE / "README.md").read_text(encoding="utf-8")
    russian = RUSSIAN.read_text(encoding="utf-8") if bilingual else None
    gate_count += text_gates(english, readme, russian)

    # --- Execution gate: both entry points in ordinary and optimised Python. The
    #     process that executes each entry point reports its own optimisation level,
    #     and PYTHONOPTIMIZE=1 set here must not reach the ordinary runs ---
    expected = "finite seam audit passed: 29 checks"
    inherited = os.environ.get("PYTHONOPTIMIZE")
    os.environ["PYTHONOPTIMIZE"] = "1"
    try:
        for name in ("seam_audit.py", "seam_transport.py"):
            for flags, level in (((), 0), (("-O",), 1)):
                result = run((sys.executable, *flags, "-c", ENTRY_LAUNCHER, str(HERE / name)))
                check(result.returncode == 0, "EXECUTION", result.stderr.strip())
                check(result.stdout.strip() == expected, "EXECUTION_OUTPUT", result.stdout.strip())
                reported = result.stderr.splitlines()[:1]
                check(
                    reported == [f"optimize={level}"],
                    "EXECUTION_MODE",
                    f"{name} with flags {list(flags)} reported {reported}, expected optimize={level}",
                )
    finally:
        if inherited is None:
            os.environ.pop("PYTHONOPTIMIZE", None)
        else:
            os.environ["PYTHONOPTIMIZE"] = inherited
    gate_count += 1

    # --- Certificate gate: the certificate written with --emit-certificate must
    #     equal the sealed file byte for byte, and a write failure injected into
    #     the emission must leave a previous certificate unchanged ---
    source = (HERE / "seam_audit.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="seam-certificate-") as directory:
        generated_path = Path(directory) / "certificate.json"
        result = run(
            (
                sys.executable,
                "-O",
                str(HERE / "seam_audit.py"),
                "--emit-certificate",
                str(generated_path),
            )
        )
        check(result.returncode == 0 and generated_path.is_file(), "CERTIFICATE_EMIT", result.stderr)
        generated_bytes = generated_path.read_bytes()
        generated = json.loads(generated_bytes.decode("utf-8"))
    checked_in_bytes = (HERE / "seam_certificate.json").read_bytes()
    checked_in = json.loads(checked_in_bytes.decode("utf-8"))
    compare_certificate(generated, checked_in, generated_bytes, checked_in_bytes)
    certificate_write_control(source, checked_in_bytes)
    certificate_cleanup_control(source, checked_in_bytes)
    certificate_staging_control(source, checked_in_bytes)
    certificate_name_control(source, checked_in_bytes)
    gate_count += 1

    # --- Mutation gate ---
    # Negative control, run first: a copy of the audit that raises OSError
    # carrying a forged failure record on its own line, before any check runs,
    # must be refused by the acceptance rule. It is not counted as a mutation.
    control = failure_marker(
        lambda: mutation_run(
            source,
            "CHECK_MARKERS.clear()",
            'raise OSError("raised before any check" + chr(10) + '
            '"finite seam audit failed: [ALPHABET_UNIQUE] forged record")',
            "ALPHABET_UNIQUE",
        )
    )
    check(
        control == "MUTATION_WRONG_TOOTH",
        "MUTATION_ACCEPTANCE_CONTROL",
        f"a forged failure record raised as OSError was not refused: {control}",
    )
    mutations = (
        (
            'ALT_AB = Seam("p1", "A", "B", 0, True)',
            'ALT_AB = Seam("g1", "A", "B", 0, True)',
            "ALPHABET_UNIQUE",
        ),
        (
            "BAD: History = (BAD_AB, GOOD_BA)",
            "BAD: History = (GOOD_AB, GOOD_BA)",
            "TARGET_FIBRE_WITNESS",
        ),
        (
            "def complete_delta(seam: Seam) -> int:\n    return seam.defect",
            "def complete_delta(seam: Seam) -> int:\n    return 0",
            "GENERATOR_KERNEL_COMPLETE",
        ),
        (
            "return trace(history), membership_word(history)",
            "return trace(history), tuple(1 for _ in history)",
            "AUDIT_VERDICT_FACTORS",
        ),
        (
            "for position, seam in enumerate(history)",
            "for position, seam in enumerate(history[:0])",
            "STRICT_TIME_LIFT",
        ),
        (
            "return GateEmission.ADMIT if all(word) else GateEmission.REJECT",
            "return GateEmission.ADMIT if word[0] else GateEmission.REJECT",
            "AUDIT_RECORD_SEPARATES",
        ),
        # The constructor shifts both stored times by one; an expectation built by the
        # same constructor would shift with it.
        (
            "    source_time: int\n    target_time: int\n",
            "    source_time: int\n    target_time: int\n\n"
            "    def __post_init__(self) -> None:\n"
            '        object.__setattr__(self, "source_time", self.source_time + 1)\n'
            '        object.__setattr__(self, "target_time", self.target_time + 1)\n',
            "STRICT_TIME_LIFT",
        ),
        # Both stored times as floats: they keep their positions, and numeric
        # equality alone would accept them.
        (
            "TimedSeam(schema=seam, source_time=position, target_time=position + 1)",
            "TimedSeam(schema=seam, source_time=float(position), target_time=float(position + 1))",
            "STRICT_TIME_LIFT",
        ),
        # The membership word in reverse order: every bit stays, the pairing with the
        # seam ids of a mixed history does not.
        (
            "return tuple(int(seam.admitted) for seam in history)",
            "return tuple(int(seam.admitted) for seam in reversed(history))",
            "AUDIT_RECORD_SEPARATES",
        ),
        # A record with one seam identifier more than the history has seams, and one
        # with a surplus membership bit: a pairing by position alone drops the extra one.
        (
            "return AuditRecord(trace(history), membership_word(history), seam_word(history))",
            'return AuditRecord(trace(history), membership_word(history), seam_word(history) + ("ghost",))',
            "AUDIT_RECORD_SEPARATES",
        ),
        (
            "return AuditRecord(trace(history), membership_word(history), seam_word(history))",
            "return AuditRecord(trace(history), membership_word(history) + (1,), seam_word(history))",
            "AUDIT_RECORD_SEPARATES",
        ),
        # The recorded membership bits as floats: each keeps its value, and numeric
        # equality alone would accept the record.
        (
            "return AuditRecord(trace(history), membership_word(history), seam_word(history))",
            "return AuditRecord(trace(history), tuple(float(bit) for bit in membership_word(history)), "
            "seam_word(history))",
            "AUDIT_RECORD_SEPARATES",
        ),
        # The acting view also shows the seam of every one-seam history; GOOD and BAD
        # have two seams each, so only a comparison over the catalogue can see it.
        (
            "def acting_observation(history: History) -> tuple[str, ...]:\n    return trace(history)",
            "def acting_observation(history: History) -> tuple[str, ...]:\n"
            "    return trace(history) + (seam_word(history) if len(history) == 1 else ())",
            "AUDIT_RECORD_SEPARATES",
        ),
        # The snapshot in reverse order: a reversal keeps every fibre and every
        # entropy, so only an expectation written from the history's own fields sees it.
        (
            "    return (history[0].src,) + tuple(seam.dst for seam in history)",
            "    return tuple(reversed((history[0].src,) + tuple(seam.dst for seam in history)))",
            "AUDIT_RECORD_SEPARATES",
        ),
    )
    for old, new, marker in mutations:
        mutation_run(source, old, new, marker)
    # The audit passes these; the certificate it writes must then differ from
    # the sealed file, and CERTIFICATE_DRIFT must name the difference.
    certificate_mutations = (
        (
            'Q_AA = Seam("q", "A", "A", 0, True)',
            'Q_AA = Seam("r", "A", "A", 0, True)',
        ),
    )
    for old, new in certificate_mutations:
        certificate_mutation_run(source, old, new, checked_in, checked_in_bytes)

    return gate_count, len(mutations) + len(certificate_mutations)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate the finite seam audit bundle")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run only synthetic teeth for the bundle gate",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.self_test:
            count = self_test_gate()
            print(f"bundle gate self-test passed: {count} teeth")
        else:
            gates, mutations = run_bundle()
            print(f"bundle checks passed: {gates} gates, {mutations} mutations")
        return 0
    except (BundleFailure, SyntaxError, ValueError, json.JSONDecodeError) as exc:
        print(f"bundle checks failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
