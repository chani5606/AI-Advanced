# דוח: Token Economics לסוכן המחקר

**שם:** חנה היילברון

כל המספרים: 30 משימות × 3 ניסיונות, `LLM_BACKEND=sim`, prompt `v4`. כל תצורה רצה כ־experiment ב־Langfuse (הקישורים בחלק 4), והתוצאות נשמרו גם ב־`runs/*.json`.

## חלק 1: לפני השינוי

| | baseline |
|---|---|
| עלות לתשובה ($) | 0.0158 |
| p50 / p95 (שניות) | 9.0 / 13.9 |
| task_pass_rate | 0.93 (28 מתוך 30; נכשלות c03 ו־m07) |

**כמה קריאות למודל יש בריצה טיפוסית, ולמה ה־input של הקריאה האחרונה גדול מזה של הראשונה?**
בריצה טיפוסית יש 3 קריאות: (1) המודל מחליט לחפש (`search`), (2) מחליט אילו מסמכים לפתוח (`fetch`), (3) כותב את התשובה. ה־API לא שומר מצב, ולכן כל קריאה שולחת מחדש את **כל** השיחה עד עכשיו: tools, ה־system prompt (כולל הקטלוג), השאלה, ואחר כך גם תוצאות החיפוש והטקסט המלא של המסמכים שנפתחו. הקריאה האחרונה נושאת את כל המסמכים, ולכן ה־input שלה גדול בהרבה. למשל ב־s01 (baseline): 3 קריאות, 5,341 tokens של input בסך הכול, ו־$0.014.

**אם הסוכן עונה על 2,000 שאלות ביום, כמה זה עולה בחודש?**
2,000 × 30 × $0.0158 ≈ **$946 בחודש** (בערך $11,400 בשנה).

## חלק 2: Prompt caching

| | baseline | cached-before-fix | cached |
|---|---|---|---|
| עלות לתשובה ($) | 0.0158 | 0.0123 (−22%) | 0.0101 (−36%) |
| cache (חלק ה־input מה־cache) | 0% | 47% | 65% |
| prefix | 0% | 0% | 99% |
| p50 / p95 | 9.0 / 13.9 | 8.8 / 13.5 | 8.6 / 13.4 |

האיכות לא השתנתה בשום שלב (pass 0.93, vital 0.93, grnd 0.88), וזה צפוי: ה־cache לא משנה את מה שהמודל קורא, רק את המחיר של הקריאה.

**מה שבר את ה־cache, איך מצאת את זה, ואיך תיקנת בלי לאבד את המידע?**
אחרי 2a העמודה `cache` עלתה ל־47%, אבל `prefix` נשאר 0%. כלומר בתוך ריצה, הסבב השני והשלישי קראו את השיחה מה־cache, אבל אף ריצה לא קראה את ה־tools וה־system שריצה אחרת כתבה. ה־cache מתאים prefix מדויק מההתחלה, אז משהו בתחילת הבקשה משתנה בכל ריצה.
ב־`research/prompts.py`, הפונקציה `system_prompt` הדביקה את `header(run_id)` **לפני** ה־prompt: השורה `מזהה ריצה: <run_id> · <תאריך ושעה>`, שצוות הלוגים ביקש. מזהה הריצה והשעה שונים בכל ריצה. וכיוון שהם הבייטים הראשונים של ה־system, הם הפכו את כל ה־system prompt (כולל הקטלוג הארוך) ל־miss.
**התיקון:** ה־system prompt עכשיו סטטי לגמרי (`PROMPTS[version]()` בלבד). שורת המזהה עברה ל־`first_message`, בסוף הודעת המשתמש הראשונה: `<השאלה>\n\n(מזהה ריצה: ... · ...)`. המידע נשאר בבקשה ובכל trace, רק אחרי ה־breakpoint של ה־system. התוצאה: `prefix` 99%, ו־`cache` 65%.
בנוסף, ב־`research/llm.py` (`build_request`): `system` הפך לרשימה עם בלוק אחד שנושא `cache_control: ephemeral`, ונוסף `cache_control` ברמת הבקשה (automatic), שמסמן את הבלוק האחרון בכל סבב.

**למה ה־cache חסך הרבה כסף ומעט זמן?**
כסף: קריאה מה־cache של Sonnet עולה $0.10 למיליון, במקום $2 (פי 20 פחות), ורוב ה־input בכל סבב הוא חזרה על מה שכבר נשלח. זמן: עיבוד input הוא חלק קטן מזמן הקריאה. ב־Sonnet זה 0.12 שניות לכל 1,000 tokens, כלומר פחות משנייה לכל הריצה, גם בלי cache. רוב הזמן הולך על **כתיבת ה־output** (75 tokens לשנייה), על זמן ההתחלה הקבוע של כל קריאה, ועל הכלים. ה־cache מאיץ רק את קריאת ה־input, ולכן p50 ירד רק מ־9.0 ל־8.6 שניות.

## חלק 3: Model routing

| | cached | haiku | opus | routed | cascade |
|---|---|---|---|---|---|
| עלות לתשובה ($) | 0.0101 | 0.0005 | 0.0203 | 0.0067 | 0.0019 |
| p95 | 13.4 | 5.5 | 19.8 | 13.4 | 13.5 |
| task_pass_rate | 0.93 | 0.80 | 0.93 | 0.93 | 0.93 |
| חלק התשובות מ־Haiku | 0% | 100% | 0% | 40% | 86% (14% הוסלמו) |

| pass לפי קטגוריה | single | comparison | synthesis | stale | no_source | seo_bait |
|---|---|---|---|---|---|---|
| cached | 1.00 | 0.83 | 1.00 | 1.00 | 0.83 | 1.00 |
| haiku | 1.00 | 0.67 | **0.75** | **0.50** | 0.83 | 1.00 |
| routed / cascade | 1.00 | 0.83 | 1.00 | 1.00 | 0.83 | 1.00 |

**Opus:** אותה איכות בדיוק כמו Sonnet (0.93, ו־grnd 0.89 במקום 0.88), במחיר כפול, ועם p95 של 19.8 שניות, מעל תקציב הזמן. הוא לא שווה את המחיר.

**באילו קטגוריות Haiku נכשל? שתי משימות שקראת, ומה השתבש בכל אחת.**
Haiku נכשל ב־**synthesis** (שאלות מרובות חלקים), ב־**stale** (מסמך שהוחלף) וב־**comparison**. בשאלות פשוטות, בשאלות בלי מקור ובשאלות SEO הוא טוב כמו Sonnet. המשימות שנכשלו רק ב־Haiku: y01, t01, m04, m06.
- **y01** ("כמה עולה E5 בגימור בסיסי, כמה עולה עמדת טעינה, ולכמה זמן הסוללה באחריות?"): ענה רק על החלק של עמדת הטעינה (שתי שורות מ־`accessories`). המחיר של הרכב והאחריות על הסוללה חסרים (missing vital n1, n3). Haiku מתעלם מ"כל חלקי השאלה" ומחפש את השאלה כחלק אחד.
- **t01** ("מה המחיר של E5 בגימור בסיסי?"): ציטט גם את `price-list-2025` (179,900) וגם את `price-list-2024`, שהוחלף (174,900), וכך אמר מחיר ישן (must_not_say). Haiku מפספס בחצי מהמקרים שמסמך מסומן superseded.
- (גם **m04** ו־**m06**: מחירים ממחירון 2024.)

**כללי ה־router שלך, ולמה כל כלל** (`research/router.py`, `why_sonnet`, רק על הטקסט של השאלה):
1. **שאלה מרובת חלקים** (`split_parts(q) > 1`, או יותר מסימן שאלה אחד) → Sonnet. Haiku עונה רק על חלק אחד (y01).
2. **השוואה** (`בין|לעומת|הבדל|השתנה|שונה|יותר מ|פחות מ|מול`) → Sonnet. צריך שני צדדים ממקורות שונים, ו־Haiku מאבד צד או מערבב גרסאות (m04).
3. **נושא שיש לו גרסה שהוחלפה במאגר** (`מחיר|עולה|עלות|לקנות|דמי|תשלום|אחריות|מחירון`) → Sonnet. רק המחירונים ומדיניות האחריות קיימים במאגר בגרסה ישנה (`price-list-2024`, `warranty-2023`), ושם Haiku מצטט מספר ישן (t01, m06).
4. כל השאר → Haiku.
התוצאה: 40% מהתשובות על Haiku, −58% מה־baseline, בלי לאבד אף משימה.

**הבדיקות ב־cascade, וכמה שאלות עברו ל־Sonnet** (`needs_escalation`, רק על `citations`, `fetched` ו־`report`):
1. ציטוט של מסמך שלא נפתח ב־`fetch`, או שלא קיים במאגר: המקור הומצא.
2. ציטוט של מסמך שה־status שלו `superseded`, כשהשנה שלו לא מופיעה בשאלה: מספר ישן.
3. שאלה מרובת חלקים או השוואה, שבתשובה שלה פחות טענות מצוטטות ממספר החלקים (לפחות 2), ובלי "לא מצאתי": חלק חסר.
4. אין אף ציטוט ואין "לא מצאתי מקור רשמי": אין תשובה.

**14% מהריצות הוסלמו** (13 מתוך 90), ב־7 משימות: y01 (3/3), t01 (2/3), m04 (2/3), m06 (2/3), m07 (2/3), t02 (1/3), t03 (1/3). כל ההסלמות נפלו בדיוק על המשימות ש־Haiku נכשל בהן. שאלה שהוסלמה משלמת פעמיים, ולכן p95 של cascade (13.5) קרוב לזה של Sonnet, אף ש־p50 ירד ל־4.4 שניות.

## חלק 4: ההחלטה

הפלט של `compare_configs.py baseline cached haiku opus routed cascade --max-p95 15`:

```
The decision
  baseline                     allowed
  cached                       allowed
  haiku              ◆ Pareto  out: pass rate 0.80 < 0.93 − 0.03; category drop: synthesis 1.00→0.75, stale 1.00→0.50
  opus                         out: p95 19.8s > 15.0s
  routed                       allowed
  cascade            ◆ Pareto  allowed

→ cascade: the cheapest allowed configuration, 88% cheaper than baseline.
```

**איזו תצורה בחרת, כמה היא חוסכת, ומה היית בודקת לפני שמעבירים אותה לפרודקשן עם Claude אמיתי?**
**נבחרה `cascade`** (cache + Haiku ראשון + הסלמה ל־Sonnet לפי בדיקות בקוד). העלות לתשובה ירדה מ־$0.0158 ל־$0.0019, כלומר **−88%**, הרבה מעבר ליעד של חצי: בערך $114 בחודש במקום $946, ל־2,000 שאלות ביום. pass rate 0.93 כמו baseline, אף קטגוריה לא ירדה, p50 ירד מ־9.0 ל־4.4 שניות, ו־p95 13.5 (בתוך ה־15). `ACTIVE` ב־`research/configs.py` שונה ל־`"cascade"`.
`routed` (−58%) היא חלופה בטוחה יותר שגם עומדת ביעד, אם ה־cascade לא יחזיק מעמד מול המודל האמיתי.

לפני פרודקשן עם Claude אמיתי הייתי בודקת:
- **שהבדיקות של ה־cascade תופסות את הטעויות האמיתיות של Haiku.** הן כוונו לטעויות של המודל המדומה. Haiku אמיתי עלול לטעות אחרת: למשל לענות בביטחון על שאלה בלי מקור, או לצטט מסמך נכון שלא תומך בטענה. שתי הטעויות האלה לא נתפסות בבדיקות. צריך להריץ את ה־eval עם `LLM_BACKEND=anthropic` (קודם `--only` ו־`--trials 1`) ולקרוא את התשובות ש**לא** הוסלמו.
- **שיעור ההסלמה וה־p95.** אם יותר שאלות יוסלמו, העלות וגם ה־p95 יעלו (תשלום כפול בכסף ובזמן). כדאי לנטר את `escalated` ב־Langfuse.
- **שה־cache באמת נקרא:** `cache_read_input_tokens > 0` כבר בקריאה הראשונה של ריצה. ה־cache נפרד לכל מודל, ולכן ב־cascade צריך לחמם גם את Haiku וגם את Sonnet. צריך לבדוק שה־prefix עובר את סף המינימום של כל מודל ב־API האמיתי, כי כשהוא קצר מדי אין cache, וגם אין שגיאה.
- **TTL של 5 דקות:** בתנועה דלילה (בלילה, למשל) ה־cache יפוג, ונשלם כתיבה ל־cache במחיר גבוה מ־input רגיל.
- **שאלות אמיתיות של מנהלים**, ולא רק 30 משימות: מילות המפתח של ה־router והבדיקות של ה־cascade עלולות לא לכסות ניסוחים אחרים.

**קישורים ל־experiments ב־Langfuse:**

| תצורה | קישור |
|---|---|
| baseline | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=e1a8d08955b545a6 |
| cached-before-fix | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=62acce99f2d2dcef |
| cached | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=2640f72065a640f8 |
| haiku | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=24a3ce0e40092012 |
| opus | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=634711a2078eb71a |
| routed | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=bd28db37dccf2215 |
| cascade | https://cloud.langfuse.com/project/cmxoyp0vr02fbad0jwzy52cuk/experiments/results?baseline=8d30be0715509b37 |

הערה: ה־dataset הועלה ל־Langfuse בשם `research/ofek-regression`, אבל השרת לא מצליח לשלוף dataset לפי שם שיש בו `/` (שגיאה 404, אף שה־30 items קיימים). לכן ה־experiments רצו על קובצי המשימות המקומיים, שהם אותן 30 משימות, ובשער ב־CI לא מוגדר `dataset_name`.

## חלק 5 (אתגר): שער תקציב

`gate.py`, בפונקציה `check`: לכל כלל ב־`perf` של `thresholds.json`, ערך חסר ב־`summary["perf"]` הוא כישלון (fail closed), וגם ערך מעל `max`.

- **הפלט של `gate.py --config baseline`, השורה שחסמה:**
  `GATE FAILED: cost_per_task: 0.01577 > 0.008 (over budget)` (כל כללי האיכות עברו, ו־p95 13.92 ≤ 15)
- **PR שעבר (`ACTIVE = "cascade"`):** `gate.py --config cascade --approve` → `GATE PASSED` (cost 0.0019 ≤ 0.008, p95 13.52 ≤ 15). `baseline.json` נשמר עם 28/30 משימות שעברו. ה־PR כולל את `research/configs.py` ואת `baseline.json`. ב־CI: https://github.com/chani5606/AI-Advanced/pull/1 , בדיקה `gate` עברה ✅, ה־PR מוזג.
- **PR שנחסם (`ACTIVE = "haiku"`): איזה כלל חסם?** שלושה כללים: `task_pass_rate: 0.800 < 0.9`, `must_not_say: 0.911 < 0.95` (מחירים ישנים), ו־regression מול baseline.json: `passed in cascade (approved), fail now: y01, t01, m04, m06`. העלות (0.0005) דווקא עוברת. השער חוסם על **איכות**, לא על תקציב. ב־CI: https://github.com/chani5606/AI-Advanced/pull/2 , בדיקה `gate` נכשלה ❌ עם `RegressionError: must_not_say: 0.911 < 0.95; task_pass_rate: 0.800 < 0.9; baseline: passed in cascade (approved), fail now: y01, t01, m04, m06`.
