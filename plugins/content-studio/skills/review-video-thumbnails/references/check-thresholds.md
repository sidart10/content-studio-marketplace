# Check thresholds and calibration

All checks run locally and cost nothing. Calibrated on 2026-10-12 against thumbnails and photos the creator had already rated. Change a threshold only with new evidence, and record it here.

| Check | Fail | Warn | Calibration |
|---|---|---|---|
| format | not 1280x720 | over 2 MB (the final export compresses) | YouTube limit 2 MB |
| likeness | The creator image not ledger "yes" | n/a | hard gate; ledger is the creator's word |
| face | no face, face under 15% of frame height, or cut by the edge | under 20% | approved finals: A 39%, B 37%, C 25–30% |
| eye openness | never fails | mean outside 0.17–0.50 | info only, see below |
| text-words | over 8 headline words | over 5 | `role: detail` text is not counted |
| headline-ocr | a baked thumbnail has no `plate_text` (and no `no_text_ok`), or Apple Vision can't read the `plate_text` letters in order (spaces ignored) | OCR could not run |
| text-face | text covers over 0.5% of the face box (+8% pad) | n/a | |
| text-subject | n/a | over 2% of text on hair/hands/body | |
| badge | text or logo in the bottom-right 190x64 px | n/a | YouTube duration badge |
| phone-text | headline cap height under 5 px at 168 px wide | under 7 px | A 9.8 px, B 12.1 px |
| phone-detail | never fails | under 7 px | "you.md" 2.6 px, "(to your AI)" 3.7 px |
| contrast | text/background under 1.8:1 | under 3:1 | A 13.9:1, B 20.2:1 |
| colour | never fails | under 2% of the frame 120–180° from the main colour (no second colour) | reel examples 10–26% (4/4 pass); style-set outliers 24/40 pass; the creator's live memory 0.0%, HF 1.9% (2026-11-05, `design-video-thumbnail/references/colour-theory.md`) |
| halo | over 3% of the hair edge is a light fringe | over 1% | light-background photo matted on the cabinet: 11.8%; black-background sources: 0.0–0.1% |
| logos | logo not in the kit (the build also stops) | n/a | |
| honesty | a visible claim has no `proof`, or accusation wording without `honesty_signoff` | n/a | words: lying, lies, scam, fraud, exposed, stealing… |
| title | n/a | no title or no `title_proof` | The creator picks titles |

## Eye openness is information, not a gate

Measured with Apple Vision landmarks (eye height / eye width), mean of both eyes:

| Image | Openness | The creator's verdict |
|---|---|---|
| smiling finals (A) | 0.20–0.25 | yes |
| B v1, hands on cheeks | 0.32 | close: "eyes look weird and sleepy" |
| B v2, eye fix wide | 0.41 | yes: "sorta better" |
| C v1, hands on head | 0.35 | close: sleepy |
| C v2, eye fix wide | 0.43 | close: "crazy big eyes" |
| C v3, eye fix subtle | 0.41 | yes |

Smiles naturally narrow the eyes, and the gap between "sleepy", "approved" and "crazy big" is smaller than the gap between expressions. So the number only flags extremes. The creator's ledger rating stays the real gate.

## Face detection

Vision's landmark request alone missed the face in B (hands on cheeks, mouth open). `tools/thumbnails/checks/face_metrics.py` therefore runs the rectangle detector first and passes its boxes to the landmark request.
