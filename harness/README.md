# Finite seam reference audit

This directory contains the executable finite model declared in §12 of
`The-Physics-of-Abstraction.md`. It uses only the Python standard library.

## Run

From this directory:

```powershell
python seam_audit.py
python -O seam_audit.py
python check_bundle.py
```

Expected output from the first two commands:

```text
finite seam audit passed: 29 checks
```

A plain run prints only this summary line. `python seam_audit.py
--emit-certificate PATH` also writes the deterministic certificate to `PATH`;
the bundle gate does this in a temporary directory and compares the bytes with
`seam_certificate.json`.

Expected output from the bundle command:

```text
bundle checks passed: 13 gates, 15 mutations
```

`seam_transport.py` remains as a compatibility entry point and executes the
same audit in both ordinary and optimised Python modes.

## Gate decomposition

A gate is one named validation section counted at runtime by a live
`gate_count` variable; self-test teeth are included in the total; mutations
are reported separately.

The totals below describe the current validator. The manuscript records the
earlier 14/15-gate bundle with four mutations. The audit keeps its 29 named
checks in the same order and its certificate byte for byte; `STRICT_TIME_LIFT`
and `AUDIT_RECORD_SEPARATES` test more than they did when the manuscript was
signed (see What is checked).

English-only (Russian manuscript absent):

- 6 self-test teeth. Five run their gate on a synthetic damaged input, which
  must raise that gate's own marker, and on a clean input, which must pass:
  bare-assert detection, hidden codepoints, bilingual heading drift, the
  inventory gates (missing file, carriage return, absent manuscript), and the
  English required anchors without a Russian text. The sixth, gate-count
  integrity, requires the text gates to count two gates without a Russian text
  and three with one;
- 7 unconditional live gates (harness inventory, document inventory with LF
  check, bare-assert absence, public hygiene, English required anchors,
  execution of both entry points in ordinary and optimised Python,
  certificate equality and write safety).

Total English-only: **13 gates**.

When `The-Physics-of-Abstraction.ru.md` is present, one additional
conditional gate arms:

- bilingual structure (heading sequence, display-math delimiters,
  fenced-block counts, Russian required anchors).

Total bilingual: **14 gates**.

**Arming rule.** English checks are always armed. Russian and bilingual
checks arm only when the Russian manuscript exists. An English-only green
verdict does not certify a later bilingual bundle: adding the Russian
edition enlarges the audited object and requires a new verdict under the
bilingual gate count.

## What is checked

The reference audit:

- exhaustively enumerates all 182 typed histories of length one through three
  over eight visible seam schemas; word position supplies the strict time lift,
  and every history must lift to exactly one occurrence per position `k`,
  carrying schema `k` from time `k` to `k + 1`, read field by field rather than
  through the constructor that built the occurrence;
- verifies the shared-trace target fibre with one persistent and one
  non-persistent history;
- computes the declared `H(L | Y)` and `H(J | Y)` values for the target,
  `p/q`, and singleton catalogues;
- checks both failure and success of finite fibre factorisation;
- separates the snapshot view, the audit-only membership view, and the richer
  seam-identifier lineage view;
- checks that the acting view and the recorded snapshot each equal the
  history's first source followed by every seam's destination, written from
  the history itself, on every enumerated history, that the categorical emission computed from the membership word alone
  equals the uninterrupted verdict on every enumerated history, and that the
  recorded seam identifiers and membership bits each equal the history's own, in
  order and with nothing left over;
- verifies terminal cancellation without uninterrupted persistence;
- checks kernel completeness on the declared generator schemas in one sealed
  audit frame and exhibits a blind generator instrument with a false neutral
  certificate;
- constructs the three-way fibre decision: admit, reject, or insufficient
  observation;
- exhibits two distinct wide persistence subcategories compatible with the
  same unlabelled transition category;
- checks finite local-to-global drift, affine-grid equivalence, separated
  identity/adaptive/burden coordinates, and the finite-decimal guard.

The raw seam record is modelled as an audit-only record. The acting observation
contains the snapshot trace, while a minimal categorical emission is derived
outside the acting state. Membership bits determine the persistence verdict;
they do not, in general, reconstruct the full lineage label. Because all views
coexist in one importable module, this is an informational factorisation model,
not an enforced process, API, causal, or security boundary.

## Bundle integrity

`check_bundle.py` verifies:

- required-file inventory, and LF-only line endings in the harness files and
  the manuscripts;
- absence of bare Python `assert` statements;
- ordinary and `python -O` execution of both entry points; each runs through a
  one-line launcher that writes the optimisation level of the executing process
  to standard error and then runs the entry point as `__main__`, and the gate
  requires levels 0 and 1 while `PYTHONOPTIMIZE=1` is set in the bundle's own
  environment, which the subprocess helper drops;
- byte equality of a certificate written with `--emit-certificate` and the
  sealed `seam_certificate.json`; this guards the sealed file against drift and
  does not confirm the audit by itself;
- a write failure injected into a copy of the audit during emission must leave
  a previous certificate at the destination unchanged and no temporary file
  behind;
- when removing the temporary file also fails after such a write failure, the
  write failure must remain the reported error, exactly one temporary file must
  be left, and the warning must name that file; when stderr itself fails on
  that warning, the write failure must still be the reported error;
- emission must replace a previous certificate when a stale file sits at the
  name a staging file built from the destination name and process id would
  take, and must leave that file as it was; where the platform reports a
  usable file-name limit, a destination name of exactly that length must be
  published;
- a destination whose name has the staging form must never be opened as the
  staging file: with the random draw fixed to the destination's own name and
  then to another, a run stopped after the first byte leaves the destination
  absent and only the second draw's file behind, and an uninterrupted run
  publishes the sealed bytes there; the same holds for a destination that
  differs from the first draw only in letter case, which a case-insensitive
  directory treats as the same entry;
- English required anchors (always-on);
- English/Russian numbered-heading and display-math structure (when Russian
  is present);
- hidden Unicode controls, patent-number prefixes and logical quote punctuation;
- synthetic teeth for the gate itself: five run gates on damaged inputs and on
  a clean one (the inventory tooth runs both inventory gates), including the
  English anchors gate without a Russian text, and one checks that the live gate
  count follows the gates that ran;
- fifteen scratch mutations that must be rejected: alphabet collapse,
  destruction of the target-fibre witness, replacement of the complete generator
  instrument by a blind one, removal of the audit-membership signal, an empty
  time lift, an emission that reads only the first membership bit, a time-lift
  constructor that shifts both stored times, a time lift that stores both
  times as floats, a membership word in reverse
  order, an audit record with a surplus seam identifier, one with a surplus
  membership bit, one whose membership bits are floats, an acting view that shows the seam of every one-seam
  history, and a snapshot trace in reverse order count as rejected only when
  the audit prints its own one-line failure record for the expected marker; the
  fifteenth, a renamed `q` seam, passes the
  audit, and the certificate comparison must reject it as `CERTIFICATE_DRIFT`;
- and one negative control, run before the mutations: a copy of the audit that
  raises `OSError` carrying a forged failure record before any check must not
  be credited as a detection. It is not counted as a mutation.

To run only the synthetic gate teeth:

```powershell
python check_bundle.py --self-test
```

The bundle verifies this finite declaration only. It does not certify a real
synthetic, biological, or physical persistence claim.
