# Idea research practices (web research, 2026-10-17)

Evidence base: mostly tool-vendor documentation (vidIQ, OutlierKit, OverseerOS, Spotter) plus Paddy Galloway's documented
process. No published rubric from Colin and Samir or Jay Clouse. Weights below are a synthesis, to be tuned against
The creator's own results.

## Practices this skill follows
1. **Outliers against the creator's own median**, never raw views and never the mean (one viral hit distorts a mean).
   About 10 comparable recent posts, at least 8 for a trusted baseline; Shorts and long-form baselined separately.
   (vidIQ outliers; OverseerOS "outlier trap"; Ordinal on LinkedIn engagement.)
2. **Age-fair:** posts under 30 days use velocity (views per day ÷ the creator's usual views per day).
3. **Bands, not one cutoff:** under 2x normal; 3 to 10x worth studying; over 20x usually news, celebrity or luck,
   so it is capped and never the only evidence. (Galloway: 3 to 4x minimum; OutlierKit.)
4. **Copy the demand, not the packaging; look for repeats.** A pattern counts when 3+ outliers or 2+ creators share it.
5. **Topics need breadth:** several distinct creators on more than one platform. Score momentum (recent vs prior two
   weeks) separately from size. Missing signals are rescaled, not scored zero.
6. **Problem mining:** cluster comments, Reddit threads and replies by theme; rank by distinct people asking; reuse
   their own words for hooks and titles.
7. **Demand and gap:** search volume band and trend, plus how old and how good the top existing answers are (good
   answers older than 6 months, or before the latest model or release, count as a gap).
8. **Format routing:** search demand plus a gap → long-form or tutorial. Short-lived launch or one narrow question → Short
   plus same-day X post. Mostly X/LinkedIn discussion with little search → text post first, promote to video if it
   beats the creator's own median by 3x. Ideas can carry several formats.
9. **Galloway's filter:** works for core, casual and new viewers; the creator can make it with real proof; a title and
   thumbnail are imaginable; he is excited. One card per surviving idea: pitch, title, why it will work, evidence.
10. **Feedback loop:** after 7 and 28 days, log each published piece's own multiple against its predicted score and
    retune weights quarterly (measure-video-performance owns the checkpoints).

## Topic score (0 to 100)
| Signal | Weight | Measure |
|---|---|---|
| Proven outlier demand | 25 | Best multiple in the topic vs median baseline, velocity under 30 days, capped at 20x; counts only with 3+ outliers or 2+ creators |
| Breadth and momentum | 20 | Distinct creators (log), platforms, share of posts in the last 14 days |
| Audience questions | 15 | Distinct people asking across comments, Reddit, X replies |
| Search demand and gap | 15 | Volume band and trend; age and quality of the top 5 answers |
| Fit and credibility | 15 | The creator can show real proof; links to his own past winners; the angle matches his point of view (VOICE.md "Point of view on AI": benefit-first, never fear-led) |
| Packaging readiness | 10 | A title, thumbnail idea and one-line pitch exist |

Penalties: minus 10 when the only evidence is one 20x+ outlier; minus 10 when recent good answers already cover it.

## Slate priority (0 to 100)
Every idea creator marks Make goes into his slate (`python3 -m tools.research.ideas.ideas_run slate`, the creator 2026-10-18: "rank them and prioritize them,
... which ones are going through video"). Route first: a long video (long-form, or a tutorial that is not a Short), a
Short, or a stand-alone post (only X or LinkedIn); everything else it was tagged with rides along with the main piece.
Within a route, the creator's lane wins (next, soon, none, backlog), then priority:

| Part | Weight | Measure |
|---|---|---|
| Topic strength | 35 | That topic card's score this run; 50 when the idea has no card |
| Audience demand | 25 | Idea bank demand (asks x5, evidence x1) x4, capped at 100 |
| Timeliness | 15 | Launch news 100 in its first week, 60 in its second, 20 after; evergreen 50 |
| Ease | 15 | Post 100, Short 70, long video 35 |
| The creator's own proof | 10 | 100 when his own work is the evidence, else 30 |

Suggested first: the top unplaced picks per route (`slate.suggest_first` in `assets/creator-routine.json`), at most one
per topic, so the first picks don't all come from one topic. The slate ranks; the creator starts work.

## Sources
vidIQ outliers https://support.vidiq.com/en/articles/9660010-outliers · OverseerOS https://www.overseeros.com/blog/youtube-outlier-trap ,
https://www.overseeros.com/blog/youtube-breakout-videos · OutlierKit https://outlierkit.com/resources/outlier-scores/ ·
Paddy Galloway on Creator Science https://creatorscience.com/podcast/paddy-galloway-2/ · Ordinal
https://www.tryordinal.com/blog/social-media-engagement · Kinetk narrative intelligence https://www.kinetk.ai/research/05-narrative-intelligence ·
YouTube Research tab https://searchengineland.com/youtube-research-search-insights-383554
