# NEXUS-AI — License Decision

**Status:** ✅ **Approved — Apache License 2.0**  
**Decision date:** 2026-12-02  
**Prepared by:** Principal Software Architect  
**Analysis date:** 2025-11-26  

---

## 0. Outcome

The project owner approved the **Apache License 2.0** on 2026-12-02, following
the recommendation in section 5 of this document.

| Item | Value |
|------|-------|
| SPDX identifier | `Apache-2.0` |
| `LICENSE` file | Present at repository root, full Apache License 2.0 text |
| `NOTICE` file | Present at repository root, with third-party attribution |
| `pyproject.toml` | `license = "Apache-2.0"`, `license-files = ["LICENSE", "NOTICE"]` |
| License classifier | Removed — PEP 639 supersedes classifiers with SPDX expressions |

The "Required Actions Upon Approval" in section 6 have been carried out. The
license header step (item 2) was deliberately **not** applied: per-file
headers on every source file add noise without legal benefit, since the
repository-level `LICENSE` file already covers the whole work.

---

## 1. Executive Summary

This document presents the practical implications of three candidate licenses for NEXUS-AI:
- **MIT License** (permissive)
- **Apache-2.0** (permissive with patent grant)
- **GPL-3.0** (copyleft)

**No license has been selected.** This proposal is for discussion and explicit approval by the project owner.

---

## 2. License Comparison

### 2.1 MIT License

| Aspect | Details |
|--------|---------|
| **Type** | Permissive |
| **Commercial Use** | ✅ Allowed |
| **Modification** | ✅ Allowed |
| **Distribution** | ✅ Allowed |
| **Private Use** | ✅ Allowed |
| **Patent Grant** | ❌ No explicit grant |
| **License Compatibility** | Compatible with all licenses |
| **Attribution Required** | ✅ Copyright notice + license text |
| **Sublicensing** | ✅ Allowed |

**Practical Implications:**
- Maximum adoption friction — companies can use, modify, embed without obligations
- No protection against proprietary forks
- No patent protection for contributors/users
- Simplest compliance for downstream users
- Used by: pytest, Hypothesis, FastAPI, Typer, Rich, Pydantic

### 2.2 Apache License 2.0

| Aspect | Details |
|--------|---------|
| **Type** | Permissive |
| **Commercial Use** | ✅ Allowed |
| **Modification** | ✅ Allowed |
| **Distribution** | ✅ Allowed |
| **Private Use** | ✅ Allowed |
| **Patent Grant** | ✅ Explicit patent license from contributors to users |
| **License Compatibility** | GPLv3 compatible (one-way); not GPLv2 compatible |
| **Attribution Required** | ✅ Copyright notice + license text + NOTICE file if present |
| **Sublicensing** | ✅ Allowed |

**Practical Implications:**
- Strong patent protection — contributors grant patent licenses to users
- Requires preserving NOTICE file if present
- Slightly more complex compliance than MIT
- Used by: TensorFlow, Kubernetes, Apache projects, mutmut, Cosmic Ray

### 2.3 GNU General Public License v3.0 (GPL-3.0)

| Aspect | Details |
|--------|---------|
| **Type** | Strong copyleft |
| **Commercial Use** | ✅ Allowed (with conditions) |
| **Modification** | ✅ Allowed (must share changes) |
| **Distribution** | ✅ Allowed (must provide source) |
| **Private Use** | ✅ Allowed (no distribution = no obligation) |
| **Patent Grant** | ✅ Explicit patent license |
| **License Compatibility** | Only compatible with GPLv3-compatible licenses |
| **Attribution Required** | ✅ Copyright notice + license text + source offer |
| **Sublicensing** | ❌ Not permitted — downstream must use GPL-3.0 |

**Practical Implications:**
- **Viral effect**: Any derivative work distributed must be GPL-3.0
- **SaaS loophole**: AGPL-3.0 would be needed to cover network use
- **Corporate adoption barrier**: Many companies ban GPL in proprietary products
- **Plugin/extension ambiguity**: Unclear if CLI plugins count as derivative works
- Used by: Linux kernel (GPL-2.0), GCC, Git (GPL-2.0), some testing tools

---

## 3. NEXUS-AI Specific Considerations

### 3.1 Product Architecture Factors

| Factor | Impact on License Choice |
|--------|-------------------------|
| **Local-first CLI** | Distribution = binary/script download; GPL triggers source obligation |
| **Plugin/extension model (planned)** | GPL creates ambiguity about plugin licensing |
| **Embedding in CI/CD** | MIT/Apache allow proprietary CI pipelines; GPL may not |
| **Potential SaaS/Studio future** | AGPL would be needed for network-use copyleft |
| **Dependencies** | All current deps (pytest, Hypothesis, Typer, Rich, Pydantic) are MIT/Apache/BSD — compatible with any choice |

### 3.2 Business Model Hypotheses

| Model | MIT | Apache-2.0 | GPL-3.0 |
|-------|-----|------------|---------|
| **Open core (free CLI, paid Studio/Cloud)** | ✅ Compatible | ✅ Compatible | ⚠️ Complex — GPL on free tier, proprietary on paid |
| **Professional services/support** | ✅ Compatible | ✅ Compatible | ✅ Compatible |
| **Enterprise licensing (dual license)** | ❌ Hard — no leverage | ⚠️ Possible with patent portfolio | ✅ Natural fit — sell commercial license |
| **Community-driven, no monetization** | ✅ Best | ✅ Good | ✅ Good |

### 3.3 Competitor Licensing

| Tool | License |
|------|---------|
| pytest | MIT |
| Hypothesis | MPL-2.0 (weak copyleft) |
| mutmut | Apache-2.0 |
| Cosmic Ray | Apache-2.0 |
| coverage.py | Apache-2.0 |
| Qodo | Proprietary |
| Diffblue | Proprietary |
| Sonar | Proprietary (community edition: LGPL) |

---

## 4. Recommendation Matrix

| Criterion | Weight | MIT | Apache-2.0 | GPL-3.0 |
|-----------|--------|-----|------------|---------|
| **Maximize adoption** | High | ★★★ | ★★★ | ★☆☆ |
| **Patent protection** | Medium | ☆☆☆ | ★★★ | ★★★ |
| **Prevent proprietary forks** | Low | ☆☆☆ | ☆☆☆ | ★★★ |
| **Enable open-core business** | Medium | ★★★ | ★★★ | ★☆☆ |
| **Dependency compatibility** | High | ★★★ | ★★★ | ★★★ |
| **Corporate-friendly** | High | ★★★ | ★★★ | ★☆☆ |
| **Simplicity** | Medium | ★★★ | ★★☆ | ★☆☆ |
| **Community norms (Python testing)** | Medium | ★★★ | ★★★ | ★★☆ |

**Weighted Score**: MIT ≈ 2.8 | Apache-2.0 ≈ 2.7 | GPL-3.0 ≈ 1.8

---

## 5. Recommendation

### Primary Recommendation: **Apache-2.0**

**Rationale:**
1. **Patent grant** — Critical for a verification tool that may execute arbitrary code; protects users and contributors
2. **Permissive enough** — Allows commercial adoption, embedding in CI, open-core models
3. **Industry standard** — Used by mutmut, Cosmic Ray, coverage.py (core ecosystem)
4. **NOTICE file** — Can include attribution for bundled schemas, documentation
5. **Future-proof** — Compatible with potential AGPL-3.0 transition for SaaS components

### Alternative: **MIT**

**Rationale:**
1. Maximum simplicity and adoption
2. Aligns with pytest, Hypothesis, Typer, Rich, Pydantic
3. If patent risk is deemed low (no novel algorithms, standard testing techniques)

### Not Recommended: **GPL-3.0**

**Rationale:**
1. Adoption barrier for commercial users
2. Plugin/extension licensing ambiguity
3. No clear business model requiring copyleft leverage
4. AGPL-3.0 would be needed for any future network service anyway

---

## 6. Actions Taken Upon Approval

Completed on 2026-12-02:

1. ✅ **Created `LICENSE`** at repository root with the full Apache License 2.0 text.
2. ⛔ **License headers on every source file** — deliberately skipped. The
   repository-level `LICENSE` already covers all files, and per-file headers
   add maintenance noise without legal benefit.
3. ✅ **Updated `pyproject.toml`** with the SPDX identifier `Apache-2.0` and
   `license-files = ["LICENSE", "NOTICE"]`.
4. ✅ **Added `NOTICE`** at repository root, including third-party dependency
   attribution.
5. ✅ **Updated `README.md`** with the license section.
6. ✅ **Documented licensing in `CONTRIBUTING.md`**.
7. ✅ **Added a CI license check** that verifies the `LICENSE` and `NOTICE`
   files exist, that `pyproject.toml` declares `Apache-2.0`, and that the
   built wheel carries `License-Expression: Apache-2.0` plus the `LICENSE` file.

---

## 7. References

- [Choose a License](https://choosealicense.com/)
- [SPDX License List](https://spdx.org/licenses/)
- [GPL-3.0 vs Apache-2.0 Compatibility](https://www.gnu.org/licenses/license-compatibility.html)
- [Apache-2.0 Patent Grant Analysis](https://www.apache.org/licenses/LICENSE-2.0.html#patent)