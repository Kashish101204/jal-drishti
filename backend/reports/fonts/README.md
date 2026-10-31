# Fonts for the PDF reports (F22, blueprint §10.2)

| File | Font | Version | Used for |
|---|---|---|---|
| `NotoSans-Regular.ttf` | Noto Sans Regular | 2.015 | Latin letters, digits, symbols (all reports) |
| `NotoSansDevanagari-Regular.ttf` | Noto Sans Devanagari Regular | 2.007 | Hindi text |
| `NotoSansGurmukhi-Regular.ttf` | Noto Sans Gurmukhi Regular | 2.004 | Punjabi text |

- Source: the official Noto fonts repository, `notofonts/notofonts.github.io`
  (`fonts/<Font>/hinted/ttf/`), downloaded 2026-10-31 through its jsDelivr mirror
  (`cdn.jsdelivr.net/gh/notofonts/notofonts.github.io@main/...`).
- Licence: SIL Open Font License 1.1 (`OFL.txt`), which allows the fonts to be bundled with the
  project.
- Hindi and Punjabi need text shaping (vowel signs before consonants, joined letters). ReportLab
  does this with its `shaping` extra (uharfbuzz), approved as P-24 (decisions.md D-095).
