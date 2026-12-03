# Tidyscope: 300 Interview Questions and Answers

Answers are written in the first person, the way you'd say them in an interview. Keep each answer to
30–60 seconds; give the short version first, then offer to go deeper. The full explanations are in
[PROJECT_NOTES.md](PROJECT_NOTES.md).

**Sections**
1. Project overview and motivation (Q1–20)
2. Reading files and detecting types (Q21–40)
3. Data cleaning (Q41–60)
4. Profiling and the quality score (Q61–72)
5. Statistics and EDA (Q73–97)
6. Insights (Q98–109)
7. Machine learning (Q110–144)
8. Ask: the question-answering engine (Q145–166)
9. SQL (Q167–180)
10. Dataset description and suggested questions (Q181–194)
11. Filters and the Explore dashboard (Q195–212)
12. Exports: code, notebook, report, PowerPoint (Q213–226)
13. Backend and API design (Q227–244)
14. Frontend (Q245–262)
15. Testing (Q263–276)
16. Deployment, security and scale (Q277–288)
17. Design decisions, trade-offs and what's next (Q289–300)

---

## 1. Project overview and motivation

**Q1. Tell me about your project in one minute.**
Tidyscope is a web app that does the first week of a data analyst's work automatically. You upload a CSV or
Excel file, and it explains what the data is about, suggests questions the data can answer, cleans it with
steps you can review, finds patterns, lets you filter everything like a Superset dashboard, answers questions
in plain English with the pandas and SQL code, trains honest baseline models and exports a PowerPoint deck and
a notebook. What makes it different is that there's no LLM: every number comes from rules and statistics,
so it's explainable and tested.

**Q2. What problem does it solve?**
The first pass over a new dataset is slow, repetitive and easy to get wrong. Quick scripts make silent
mistakes, like pandas turning the text "None" into a missing value. Business users can't code, and data
scientists don't trust black boxes. Tidyscope does that first pass in seconds and shows its reasoning and code
for every step, so people can both use it and trust it.

**Q3. Who are the users?**
Three groups, which is why it has three explanation modes. Learners get "Learn" mode, which teaches why each
step happens. Analysts get "Analyst" mode with dense statistics and reusable code. Business users get
"Business" mode with plain takeaways, filters and a ready PowerPoint deck.

**Q4. Why did you build it without an LLM?**
For trust. An LLM can invent numbers, and you can't easily test that its answer is right. With rules and
statistics, every number is computed by pandas, the code is shown, and tests run that code to prove it matches.
It's also free, instant, works offline and never sends data to a third party. The trade-off is that it
understands fewer ways of phrasing a question, so when it can't match a question it says so instead of guessing.

**Q5. What is the tech stack?**
The engine is Python: pandas, NumPy, SciPy, scikit-learn, RapidFuzz for fuzzy matching, python-pptx for decks,
nbformat for notebooks and matplotlib. The API is FastAPI. The frontend is React 18 with TypeScript, Vite,
Tailwind CSS and TanStack Query. It ships as one Docker image, with GitHub Actions for CI and a Render blueprint
for deployment.

**Q6. Walk me through what happens when I upload a file.**
The upload returns immediately with a session ID (HTTP 202), and the analysis runs in a background thread. The
steps are: read the file as text, detect each column's type, build a cleaning plan, apply it, profile the
data and score its quality, compute relationships, rank insights, and write the description and suggested
questions. The browser shows live progress through Server-Sent Events, then loads the result.

**Q7. How long does an analysis take?**
A few seconds for typical files. A 374-row file is almost instant. The 233,154-row Indian loan dataset with
41 columns takes about 30 seconds. After that, filters update in about half a second and most Ask questions
answer in under a second.

**Q8. What part are you most proud of?**
The guarantees. The code the app shows you is executed in tests and must reproduce what the app displays: the
cleaning script rebuilds the cleaned data exactly, the training script reproduces model scores to within
one in a million, and every SQL query is run in DuckDB and must match pandas. Also, the honest-ML features:
leakage detection and grouped cross-validation for duplicate rows.

**Q9. What was the hardest part?**
Detecting types and cleaning without being wrong. Deciding whether "None" is missing or a real category,
or whether "Bostn" is a typo of "Boston" while "A-Very Low Risk" and "C-Very Low Risk" are different categories,
needs careful rules and safety checks. I handled it by attaching evidence to every decision, applying only
safe fixes automatically, and offering risky ones as suggestions.

**Q10. How is this different from pandas-profiling / ydata-profiling?**
Profiling tools describe the data; they don't clean it, answer questions or train models. Tidyscope gives you
a cleaning plan you can review and switch off, ranked insights in plain language, a question-answering engine
with pandas and SQL, Superset-style filters, honest ML with leakage checks, and exports including a PowerPoint.
And everything is explained in three voices.

**Q11. How is it different from ChatGPT's data analysis?**
ChatGPT writes and runs code with an LLM, so its reading of your question and its code can vary between runs,
and the numbers aren't guaranteed. Tidyscope is deterministic: the same question always gives the same answer,
and the code behind it is tested. Your data never leaves the server. On the other hand, ChatGPT understands much
more varied language, which is the trade-off I chose.

**Q12. How is it different from Apache Superset or Power BI?**
Those are dashboard tools: you need to know what to build. Tidyscope builds the first analysis for you:
cleaning, insights, questions, models and a dashboard with filters, automatically. I borrowed Superset's
filter bar and cross-filtering ideas for the Explore section, and Ask gives SQL that can be pasted into
Superset or any database.

**Q13. What does "three explanation modes" mean in practice?**
Every explanation, insight and answer is generated in three versions. For example, an insight in Business mode
says "Salespersons are far more likely to have insomnia". Analyst mode adds the statistic and p-value. Learn mode
explains what Cramér's V is and why it was used. Users switch modes at the top, and the whole report changes.

**Q14. What datasets did you test it on?**
Three main ones. The Kaggle Sleep Health dataset (374 rows), which has real traps like "None" meaning no
disorder and "126/83" blood pressure. A synthetic messy retail file I generated with planted problems:
typos, placeholders, currency, duplicates and a leaky column. And a real Indian vehicle-loan default dataset
with 233,154 loans, to show it works at real-world size.

**Q15. Why did you choose the Indian loan dataset?**
I wanted a real problem from India with real stakes: which vehicle-loan borrowers default. It's large,
realistic and relatable for banks and NBFCs. The filters tell a clear story: borrowers with a high loan-to-value
ratio and a recent missed payment default at about 31%, versus 9.5% for salaried borrowers with low LTV and the
best credit score.

**Q16. Is this an AutoML tool?**
Partly, but with a different goal. AutoML tools search for the most accurate model. Tidyscope trains a few
strong baselines quickly and focuses on honesty: is the model really better than guessing, is there leakage,
are duplicates inflating the score? It's a trustworthy first answer, not a model-tuning engine.

**Q17. How many lines of code and tests are there?**
The engine is roughly six and a half thousand lines of Python. There are 172 backend tests across 15 test
files, plus 18 frontend unit tests. CI runs everything, plus a Docker build and smoke test, on every push.

**Q18. Did you work alone? How did you plan it?**
Yes, it's a solo project. I built it in phases: reading files and detecting types first, then cleaning,
profiling, EDA and insights, then ML, then the chat engine, then exports, then the redesign with suggested
questions, then filters. Each phase had tests before I moved on, which made later changes safe.

**Q19. What would you say is the business value?**
It saves analyst hours on every new dataset, reduces silent cleaning mistakes, and gives non-technical users
direct answers with a deck they can present. For a team, the code export means the analysis is reproducible and
can move into production pipelines instead of living in someone's notebook.

**Q20. If you had one more month, what would you add?**
A large-file mode using DuckDB to query files without loading them into memory, reusing the SQL generator I
already have. That would let it handle files like the 1.9 GB NYC taxi data. After that, saved dashboards with
shareable filter links, and time-series analysis.

---

## 2. Reading files and detecting types

**Q21. Why do you read every column as text first?**
Because pandas guesses too early. By default, `read_csv` turns tokens like "None", "NA" or "null" into missing
values and guesses types. That destroys information: in the sleep dataset, "None" means "no sleep disorder".
Reading as text with `keep_default_na=False` lets my schema step decide, with evidence, what's missing and what
each type is.

**Q22. How do you detect the file's encoding?**
I try `utf-8-sig` first (UTF-8 that also handles a byte-order mark), then `cp1252` (Windows Western), then
`latin-1`, which can decode any byte. The first one that decodes cleanly wins. A test uploads a cp1252 file
with "café" in it to check this works.

**Q23. How do you detect the delimiter?**
I sniff the first part of the file for the common delimiters: comma, semicolon, tab and pipe. European CSVs
often use semicolons because the comma is their decimal separator, so this matters for real-world files.

**Q24. Which file types are supported?**
CSV, TSV, TXT and Excel (`.xlsx` and `.xlsm`). For Excel you can choose the sheet. The engine's limit is 100 MB,
and the public container is set to 25 MB to fit free hosting.

**Q25. What is a "semantic type", and how is it different from a dtype?**
A dtype is how the data is stored, such as int64 or object. A semantic type is what the data means: an ID, a
continuous number, a discrete number, a yes/no flag, a category, a date, a duration, free text, or a compound
value like "126/83". The semantic type decides how a column is cleaned, analysed and modelled. For example, an
ID stored as numbers must not be averaged.

**Q26. How do you decide a column is numeric?**
At least 95% of the non-missing values must parse as numbers, after handling currency signs, thousands
separators and percent signs. The threshold allows a few bad values, which become a cleaning issue, without
calling a text column numeric. Detection uses a sample of up to 5,000 values for speed.

**Q27. How do you detect dates?**
I try a list of common date formats and accept a column if at least 90% of values parse with one format. The
threshold is lower than for numbers because real date columns often have a few odd entries. The format is
recorded and described in plain words, like "day/month/year".

**Q28. How do you handle "None" being missing in one column but a real category in another?**
"None" and "nil" are "ambiguous tokens", decided per column. If the column is categorical and "None" appears
often enough (at least 2% of rows or 5 or more rows) next to other labels, it's a real category, such as "no
disorder". If it's rare, or the column is numeric, it's treated as missing. The reason is recorded and shown.

**Q29. What tokens do you treat as missing?**
Empty strings, NA, N/A, n.a., nan, null, #N/A, <NA>, "?", "-", "--", "missing", "undefined", #NULL! and
"not available", compared case-insensitively. These almost always mean "no value recorded".

**Q30. How do you detect identifier columns?**
By name patterns like id, code, pincode or zip, and by behaviour, such as almost every value being unique.
IDs are excluded from statistics and models, because averaging or correlating an ID is meaningless and an ID
can leak into a model.

**Q31. What is a "compound" column?**
A column where each value holds two numbers, like blood pressure "126/83" or a size "1920x1080". I detect it
with a regex for number, separator, number. The cleaning plan splits it into two numeric columns, like Systolic
BP and Diastolic BP.

**Q32. How do you handle currency and percentages?**
The schema step recognises currency symbols ($, €, £, ₹, ¥), thousands separators like "1,200.50" and percent
signs, and records them as formatting issues. The type conversion step strips them and converts to numbers,
and the generated pandas code does the same.

**Q33. How do you detect yes/no columns?**
I check for known boolean pairs: true/false, yes/no, y/n and t/f, case-insensitively. A column whose values are
one of those pairs becomes a boolean. A column with exactly two other labels becomes "binary" (a two-class
category).

**Q34. How do you find typos in categories?**
There are three levels. First, labels identical after normalising case, spaces and punctuation are high
confidence ("New York" vs "new york "). Second, labels at least 90% similar by RapidFuzz's ratio, or with the
same letters in a different order, are medium confidence typos ("Bostn" vs "Boston"). Third, labels where
one is the other plus a generic word ("Normal Weight" vs "Normal") are medium or low confidence, depending on
the extra word.

**Q35. How do you avoid merging categories that look similar but aren't the same?**
Two safety rules. If the labels contain different numbers ("Type 1" vs "Type 2"), they're never merged. If
they differ by a short code of one or two characters ("A-Very Low Risk" vs "C-Very Low Risk", which are real
credit grades in the loan data), they're never merged. I found the second rule on the real loan dataset.

**Q36. What's RapidFuzz, and why use it?**
It's a fast fuzzy string-matching library. I use its `ratio` score, which is based on edit distance, to find
typos in category labels, and to match words in Ask questions to column names and values. It's much faster than
pure-Python Levenshtein, which matters when comparing many labels.

**Q37. What happens with very high-cardinality columns?**
Typo detection skips pairwise comparison when there are more than 200 distinct labels, because it would be
slow and noisy. Those columns usually are IDs or free text anyway. EDA skips categories with more than 50
labels, and the profiler warns about high cardinality and suggests grouping rare labels.

**Q38. What is "evidence" in your schema?**
Every decision records a human-readable reason: why a column was called numeric ("98% of values parse as
numbers"), why "None" was kept as a category, why two labels look like a typo. The UI shows these reasons, so
users can see why the app did something and disagree with it.

**Q39. How do you detect durations like "1yrs 11mon"?**
A regex recognises years, months, weeks and days in text like "1yrs 11mon". The cleaning step converts it to a
single number of months (or days). The loan dataset has columns like "AVERAGE.ACCT.AGE" in this format, and
they become usable numbers.

**Q40. What about dates of birth?**
When there's a date of birth and another event date, like a loan disbursal date, the cleaning plan can derive
"age at that date". In the loan dataset it creates "Age at DisbursalDate", which is far more useful for
analysis than a raw birth date.

---

## 3. Data cleaning

**Q41. How does the cleaning plan work?**
It's an ordered list of operations, like stripping whitespace, replacing placeholders with missing, merging
category variants, splitting compound values, converting types and dropping duplicates. Each operation is an
object with a reason, a confidence level and an on/off switch. Safe fixes are on by default; risky ones are
off and offered as suggestions.

**Q42. Why use operation objects instead of one cleaning function?**
Each object can do three things: apply itself, explain itself in three voices, and generate its own pandas
code. That makes the plan explainable and reversible, and lets the exported script be built from the same
objects, so the code always matches what the app did.

**Q43. What is "safe" vs "risky" cleaning?**
Safe changes don't lose information and are almost certainly right: trimming spaces, converting "$1,200" to
1200, merging case variants. Risky changes could be wrong or remove data: low-confidence merges, or dropping
duplicate rows that might be real. Risky steps are suggestions the user switches on, so the app never silently
changes the meaning of the data.

**Q44. How does turning a step on or off work technically?**
The browser sends a PATCH request with the step ID and the new state. The server saves the choice in the
session file and re-runs the analysis from the clean data onwards, then the UI refreshes. A "reset" endpoint
restores the default plan.

**Q45. How do step IDs survive a server restart?**
Step IDs are made from what the step does: its kind and parameters, like "merge Bostn into Boston in City". The
same file always produces the same plan with the same IDs, so the saved on/off choices still match after a
restart.

**Q46. In what order are steps applied?**
Each operation type has a phase number, so the order is consistent. Whitespace is fixed first, then
placeholders become missing values, then categories are merged, compound values split, types converted,
durations and ages derived, and finally columns or duplicate rows dropped. Order matters: you must trim
spaces before you can recognise "Boston " as "Boston".

**Q47. How do you handle duplicate rows?**
The profiler counts duplicates, ignoring ID columns, since two rows that differ only by ID are still duplicate
records. Dropping them is offered as a step. In the sleep dataset, 65% of rows repeat another row, which the
app flags as a sign of synthetic or resampled data. Duplicates also change how ML is evaluated: I use grouped
cross-validation.

**Q48. Why not just drop duplicates automatically?**
Because duplicates can be real. Two customers can make identical orders. Dropping them changes counts and
rates. So the app explains the duplicates and lets the user decide, while making sure duplicates can't inflate
model scores, whatever the choice.

**Q49. How do you handle missing values?**
In cleaning, placeholders become real missing values, so they're counted and handled properly. I don't fill
missing values in the cleaned data, because filling changes the data and hides the problem. For ML, filling
happens inside the model pipeline: median for numbers, a "(missing)" label for categories. It's learned within
each CV fold to avoid leakage.

**Q50. Why don't you impute missing values in the cleaned data?**
Imputation is a modelling choice, not a cleaning fact. Filling with the mean changes distributions and
correlations, and a downloaded "clean" file with invented values would mislead people. So missing stays
missing in the data, and imputation happens only inside the ML pipeline, where it's done correctly per fold.

**Q51. How do you clean the column headers?**
Ingest trims spaces and fixes empty or duplicate header names so every column has a unique name. Names otherwise
keep their original text, because users recognise their own column names. The SQL quotes them properly when
they contain spaces or dots.

**Q52. What happens to constant columns?**
A column with only one value carries no information, so dropping it is offered in the plan. It's also excluded
from EDA and models. The reason shown is that it has the same value in every row.

**Q53. How do you test cleaning?**
The synthetic retail file has planted problems: typos like "Bostn", placeholders like "?" and "N/A", currency
"$1,200.50", percentages, stray spaces and duplicates. Tests check each one is detected and fixed. Other tests
run the generated cleaning script and check that it rebuilds the cleaned DataFrame exactly.

**Q54. Can the user see the data before and after cleaning?**
Yes. Data → Preview has a switch between "Original" and "Cleaned", showing the same rows side by side in
pages of 50. In Learn mode it suggests switching to see exactly what changed.

**Q55. How do you handle mixed types in one column, like numbers and text?**
If at least 95% of values parse as numbers, it's a numeric column, and the rest are recorded as invalid values.
They count against the validity part of the quality score and become missing after conversion, with the reason
shown. If fewer than 95% parse, the column stays text, so we don't destroy a genuinely mixed column.

**Q56. Give a real example where your cleaning beats a quick script.**
The Sleep Health dataset. A quick `read_csv` turns "None" in Sleep Disorder into NaN, so 59% of people appear to
have missing values instead of "no disorder", which breaks every analysis of the outcome. Tidyscope keeps "None"
as a category, splits "126/83" into two blood pressure columns, merges "Normal Weight" into "Normal" in BMI
category, and flags the duplicates.

**Q57. How do you generate the cleaning code?**
Each operation has a `to_code()` method that writes the pandas lines for exactly what it did. The cleaning
script is the read step plus each enabled operation's code in order. A test runs that script and compares its
output with the app's cleaned data using `pd.testing.assert_frame_equal`.

**Q58. What is the "phase" of an operation?**
A number that sets an operation's place in the order, so steps always run in a sensible sequence however the
plan was built. For example, duration conversion has phase 45, which places it after categories are fixed and
before columns are dropped.

**Q59. How would you add a new cleaning operation?**
Create an Operation subclass with its kind, phase and parameters, and implement `apply()`, `explain()` for the
three voices, and `to_code()`. Then have the cleaner add it to the plan when the schema detects the problem,
with a confidence level. Finally, add a test with a planted example and check that the generated code
reproduces the result.

**Q60. What if the cleaning is wrong for my data?**
Every step can be switched off, and the analysis re-runs instantly. Every step shows its reason and
confidence, so a user can spot a wrong one. And because the code is exported, an analyst can edit the script
for edge cases the app didn't handle.

---

## 4. Profiling and the quality score

**Q61. How is the data quality score calculated?**
It's a weighted average of four dimensions, each the share of "good" cells or rows: completeness (not
missing) 30%, validity (parses as its type) 25%, consistency (no stray spaces or category variants) 20%, and
uniqueness (not a duplicate row) 25%. That gives 0–100, plus a letter grade: A at 90 or above, B at 80, C at 70,
D at 60, otherwise F.

**Q62. Why those weights?**
Missing data affects the most analyses, so completeness weighs most. Validity and uniqueness come next because
invalid values and duplicates distort statistics and models. Consistency weighs least because it's the easiest
to fix automatically. The weights are a judgement call, and I show all four sub-scores so users can see where a
score comes from.

**Q63. Why do you cap the score at 99.9?**
Because rounding can make a file with a tiny problem show 100, which looks perfect when it isn't. If any problem
exists, the displayed score is at most 99.9. The Indian loan dataset shows 99.9 because 0.1% of values are
missing. I found this issue when real data showed a misleading 100.

**Q64. What's in a column profile?**
For every column: the count, missing number and percentage, the number of unique values, and warnings. Numbers
also get mean, median, standard deviation, min, max, a histogram and IQR outlier bounds. Categories get their
top values with counts and percentages and how many rare labels there are. Dates get the range, and text gets
average and maximum length.

**Q65. How do you detect outliers?**
With the IQR rule: anything below Q1 − 1.5 × IQR or above Q3 + 1.5 × IQR, where IQR = Q3 − Q1. It's robust
because quartiles aren't pulled by the outliers themselves, unlike a mean ± 3 standard deviations rule. The app
says outliers aren't errors by default; they should be checked.

**Q66. Why IQR and not z-scores?**
Z-scores use the mean and standard deviation, which the outliers themselves inflate, so extreme values can hide
each other. They also assume roughly normal data. The IQR rule uses quartiles, which are robust and work on
skewed data like incomes or loan amounts. It's also the rule behind box plots, so it's easy to explain.

**Q67. What warnings does the profiler give?**
For the dataset: a small dataset (under 500 rows, so statistics will be noisy), duplicate rows (critical if
over 30%, with a note that this suggests synthetic data), and missing cells. For a column: more than 40% missing,
or more than 50 distinct labels (consider grouping rare ones).

**Q68. Why warn about small datasets?**
With few rows, statistics are noisy and complex models overfit. Below 500 rows, users should treat findings
as hints, not conclusions. It's an honest caveat, in the same spirit as saying when a model doesn't beat guessing.

**Q69. How do you count duplicates "ignoring IDs"?**
I drop the identifier columns, then call pandas' `duplicated()`. Two rows that differ only in a unique row ID
are still the same record. Without this rule, a dataset with an ID column would never show duplicates.

**Q70. How is the histogram built?**
In the profiler, using NumPy histogram bins on the non-missing values; the counts and bin edges go to the UI.
The frontend draws it with CSS flex bars, so it always fits its container without JavaScript measuring.

**Q71. How do you profile a filtered subset?**
When dashboard filters are active, I re-profile only the filtered rows using the original column types and
roles. That's needed because answers like "most common occupation" or "outliers in heart rate" must use the
filtered rows' statistics, not the whole file's. On the 233k-row loan file this takes about a third of a second.

**Q72. Where is the quality score shown?**
On the Overview as a key number with its grade word ("84/100, good"), in Data → Health & fixes with the four
sub-scores and plain-language hints, in the plain-words summary, in the exported report, and in the PowerPoint
deck's data quality slide.

---

## 5. Statistics and EDA

**Q73. How do you measure relationships between columns of different types?**
I use one 0–1 strength scale with the right statistic for each pair. Number with number: the absolute Pearson
correlation. Category with category: bias-corrected Cramér's V. Number with category: the correlation ratio eta.
Each comes with a p-value. Using one scale means every pair can share one heatmap and one ranking.

**Q74. What is Pearson correlation?**
It measures how well two numeric variables fit a straight line, from −1 (perfect negative) to +1 (perfect
positive), with 0 meaning no linear relationship. I use its absolute value for strength and keep the sign for
direction in the explanation. It only captures linear relationships, which is why I also keep Spearman.

**Q75. Why keep Spearman's rho as well?**
Spearman is Pearson on ranks, so it captures any monotonic relationship (always increasing or decreasing), even
a curved one, and it's robust to outliers. If Spearman is much higher than Pearson, the relationship is curved
or outliers matter. I show it as detail in Analyst mode.

**Q76. What is Cramér's V?**
It measures association between two categorical variables, from 0 to 1. It's based on the chi-squared statistic
from the contingency table, scaled by the sample size and the number of categories. 0 means independent; 1 means
one variable completely determines the other.

**Q77. Why bias-corrected Cramér's V?**
The plain version is biased upwards, especially with small samples or many categories: it shows association
even when there's none. The Bergsma (2013) correction removes that bias, so small or high-cardinality tables
don't produce fake "moderate" links.

**Q78. What is the correlation ratio eta?**
It measures how much a numeric variable differs between the groups of a categorical variable. It's the square
root of the share of the numeric variable's variance explained by the groups. 0 means all groups have the same
mean; 1 means the groups fully separate the values. Its p-value comes from one-way ANOVA.

**Q79. What is a p-value, and how do you use it?**
It's the probability of seeing a relationship at least this strong if there were really no relationship. A
small p-value means the pattern is unlikely to be chance. I only turn relationships into insights when
p < 0.01, a stricter threshold than 0.05, because I test many pairs and want fewer false alarms. I always report
strength as well, since with big data tiny effects become "significant".

**Q80. Why is strength more important than the p-value with big data?**
With 233,000 rows, almost any difference is statistically significant, even a meaningless one. The p-value says
whether an effect exists; the strength says whether it matters. So insights need both: significance and
strength of at least 0.3 for drivers and 0.4 for pairs.

**Q81. What are your strength labels?**
0.5 and above is strong, 0.3 to 0.5 moderate, 0.1 to 0.3 weak, and below 0.1 negligible. They're common rules
of thumb for correlation-type measures, and having words helps business users read the numbers.

**Q82. How does the app pick the target column?**
It scores each column. Names like target, label, class or outcome score highest. Outcome words like default,
churn, disorder, fraud, risk or status come next. For numbers, amounts like price or salary suggest regression.
Being the last column adds points, having 2 to 10 classes suits classification, and many missing values subtract
points. The best score wins, the reasons are shown, and the user can override it.

**Q83. Why does being the last column matter?**
By convention, many datasets put the label last: Kaggle files, scikit-learn examples, exports from labelling
tools. It's only a hint, combined with the name and the number of classes, never the deciding factor alone.

**Q84. How do you decide classification versus regression?**
A categorical or binary target means classification. A numeric target with many distinct values means
regression. A numeric column with only a few values, like 0/1, is treated as categorical, so loan_default 0/1
becomes classification.

**Q85. What is target analysis?**
For the chosen target, it shows how it's distributed (class balance, or summary statistics for a number) and
ranks every other column by strength with the target. Those are the "drivers". It also prepares the charts:
group averages, stacked shares or binned lines, depending on the column types.

**Q86. What do you do with big files in EDA?**
Above 50,000 rows, I take a random sample (with a fixed seed, so it's repeatable). Correlation and association
estimates are very stable at that size, and it keeps EDA fast and within memory on free hosting. Counts in the
summary still use all rows.

**Q87. Why fix the random seed?**
So the same file always gives the same results. Determinism matters here: after a server restart, the analysis
is recomputed and must match what the user saw. It also makes tests stable.

**Q88. What charts do you use for relationships?**
It depends on the pair. Number with number: a binned line, the average of Y in 10 bins of X, which reads more
easily than a scatter plot with thousands of points. Category with number: group statistics (mean, median,
quartiles per group). Category with category: stacked shares, the percentage of each class within each group.

**Q89. Why binned lines instead of scatter plots?**
With thousands of points, scatter plots become a blob and are slow to draw. A binned line, the mean of Y within
bins of X, shows the trend clearly, works at any size and is easy to explain. Analysts can still get the raw
numbers from the code.

**Q90. What is the relationship map?**
A heatmap of the strength between every pair of columns, capped at 30 columns to stay readable, on the one 0–1
scale. Users can click any pair to see the statistic, the chart and an explanation in their chosen voice.

**Q91. Why cap the heatmap at 30 columns?**
A 30 × 30 grid has 435 unique pairs, which is already a lot to read. Beyond that, a heatmap becomes unreadable,
and the cost of computing every pair grows quadratically. I keep the most relevant columns, those closest to
the target.

**Q92. Correlation is not causation. How does the app handle that?**
It says so explicitly. Learn mode explains that a strong link is a pattern worth investigating, not proof of
cause, and the insights are worded as associations ("are more likely to have", "is linked to"). The PowerPoint's
recommendations are labelled as suggestions to verify.

**Q93. What's the minimum sample size for a statistic?**
At least 10 paired rows to compute an association, and groups below a minimum size aren't used as
extremes in insights. Small samples give wild estimates, like "100% of 2 people", so they're left out.

**Q94. How do you handle missing values in EDA?**
Each pair uses the rows where both columns have values (pairwise deletion). That uses the most data for each
pair. The trade-off is that different pairs can be based on slightly different rows, which is normal in
exploratory analysis.

**Q95. What are "caveats" in the Insights section?**
Warnings that change how results should be read, shown above the insights. For example: the data is small; 65%
of rows are duplicates, so patterns may be exaggerated; or the target is imbalanced. They come from the
profile and EDA, not from a fixed list.

**Q96. Explain chi-squared in simple words.**
It compares the counts you see in a table of two categories with the counts you'd expect if they were unrelated.
Big differences give a big chi-squared and a small p-value, meaning the categories are related. Cramér's V
rescales chi-squared to 0–1 so it can be compared across tables of different sizes.

**Q97. Explain ANOVA in simple words.**
It tests whether the averages of several groups differ more than you'd expect from random variation within the
groups. For example, does average sleep duration really differ between occupations? A small p-value means at
least one group is different. Eta then says how big the difference is.

---

## 6. Insights

**Q98. How are insights generated?**
From the EDA statistics, using templates filled with specific numbers. Kinds include key drivers of the target,
group differences ("Diastolic BP is 92.7 for Sleep Apnea vs 81 for None"), category links, lifts ("91% of
Salespersons have Insomnia vs 21% overall"), correlations, redundant column pairs and imbalance warnings. Each
has a score, three voices, the statistic behind it and chart data.

**Q99. How are insights ranked?**
Each insight gets a score from 0 to 1 based on its kind and strength. For example, a pair insight scores 0.3 plus
0.4 times its strength, so stronger relationships rank higher. Then I keep at most 15, with at most two per
column, so one strong column doesn't fill the list.

**Q100. What is a "lift" insight?**
It compares a group's rate of an outcome with the overall rate. For example, "Among Salespersons, 91% have
Insomnia vs 21% overall" is a lift of about 4.3×. These are the most actionable insights for business users
because they point to a specific group.

**Q101. How do you avoid misleading small-group insights?**
Lift insights ignore groups smaller than 10 rows or 5% of the data, whichever is bigger, and group comparisons
ignore groups below 5 rows or 2%. Without this, the top insight could be "100% of the 2 managers have
insomnia".

**Q102. What is a "redundant pair" insight?**
When two columns have a strength of at least 0.9, like Systolic and Diastolic BP or sanctioned and disbursed
loan amount, the app says they carry almost the same information. That helps analysts drop one before modelling,
and avoids repeating findings.

**Q103. Why is the text template-based instead of generated?**
Templates guarantee that every sentence is correct and uses real numbers. A language model could phrase things
more fluently but might state wrong numbers. I write three templates per insight kind, one per voice, so the
same fact is explained at three levels.

**Q104. What does an insight look like in each mode?**
Business: "Sleep Disorder 'Insomnia' is far more common when Occupation is 'Salesperson'." Analyst: the same
finding, plus the measure, its value, the strength word, the p-value and n under the card. Learn: an explanation
of how the share was compared with the overall rate, why a large gap matters, and a caution that it's an
association, not proof of cause.

**Q105. How do insights appear in the app?**
The Overview shows the top 3 as compact cards. The Insights section shows all of them with charts, with the
target picker and caveats above, and the relationship map below. The PowerPoint gets one slide per key finding.

**Q106. What's the "best lift"?**
The single most striking group-versus-overall comparison in the data, chosen among groups big enough to trust.
I reuse it in several places: as a suggested question ("What percentage of Salesperson records have Insomnia?"),
in the PowerPoint, and in the summary.

**Q107. What if no strong patterns exist?**
The app says "No strong patterns stood out in this data" instead of inventing weak ones. For the loan dataset,
"What affects loan_default?" honestly answers that nothing is meaningfully linked on its own, which is true for
credit default, where risk comes from combinations of factors.

**Q108. Can the user change the target, and what happens?**
Yes, with the target picker in Insights. The EDA re-runs for the new target, the drivers and insights update,
and any trained models are marked "stale" so the user retrains them. "Auto" goes back to the suggested target.

**Q109. How do you test the insights?**
The EDA and sleep-dataset tests check that known findings appear with the right numbers, such as the
Salesperson insomnia lift, and the synthetic data checks that planted problems and relationships are found. Because
the numbers in the text come straight from the statistics, testing the statistics also tests the sentences.

---

## 7. Machine learning

**Q110. What does the ML part do?**
It trains a baseline and three real models with cross-validation to predict the chosen target, then compares
them. It reports the best model's score against the baseline, which columns matter most (permutation
importance), and a confusion matrix or predicted-vs-actual chart. It also flags leakage and duplicates, and
exports a training script that reproduces the scores.

**Q111. Which models do you train, and why these?**
For classification: a baseline that always predicts the most common class, logistic regression, a random forest
and histogram gradient boosting. For regression: a mean baseline, ridge regression, a random forest and
gradient boosting. Together they cover a simple linear model, a bagging ensemble and a boosting ensemble, which
is a strong and fast set of baselines for tabular data.

**Q112. Why include a "dummy" baseline?**
A model is only useful if it beats guessing. On a target where 81% of rows are one class, always guessing that
class gives 81% accuracy. The baseline makes that visible, and the app says plainly when no model beats it. Many
projects skip this and report impressive-looking but useless numbers.

**Q113. What is cross-validation, and why use it?**
The data is split into k parts (folds). The model trains on k − 1 parts and is tested on the remaining one, and
this repeats until every part has been the test set. Averaging gives a more reliable score than a single
train/test split, plus a spread (±) showing how stable it is. I use up to 5 folds.

**Q114. What is data leakage?**
When information the model wouldn't have at prediction time gets into training, so test scores look much better
than real-world performance. Two common kinds: preprocessing leakage (scaling or imputing with statistics from
the whole dataset, including test rows) and target leakage (a column that's only known after the outcome, like
a refund amount when predicting returns).

**Q115. How do you prevent preprocessing leakage?**
All preprocessing (median imputation and scaling for numbers, constant imputation and one-hot encoding for
categories) sits inside a scikit-learn Pipeline with the model. During cross-validation, the whole pipeline is
fitted on the training folds only, so test rows never influence the imputation values or the scaling.

**Q116. How do you detect target leakage?**
Two checks. First, before training, any column whose strength with the target is 0.95 or more is excluded as
"almost identical to the target". Second, a single-column screen: each column alone is scored with a shallow
decision tree under cross-validation (on up to 5,000 rows, 3 folds). If one column alone scores 0.98 or more, it's
flagged as likely leakage and excluded, with the reason shown.

**Q117. Give an example of leakage your app caught.**
In the synthetic retail data, "Refund Amount" predicts "Returned" perfectly, because a refund only exists after
a return. A naive model would score nearly 100% and be useless in practice, since you don't know the refund
before the return. The app excludes it and shows: "predicts the target almost perfectly on its own (100%):
likely leakage".

**Q118. Why does the leakage screen run on a sample?**
A real leak is obvious even on a few thousand rows, since it's near-perfect. Screening every column on the full
data with cross-validation would be slow on wide, large files like the 41-column loan data. Using 5,000 rows and
3 folds keeps it fast without missing real leaks.

**Q119. What problem do duplicate rows cause in model evaluation?**
If identical rows are split between training and test folds, the model is tested on rows it has already
memorised, so the score is inflated. In the sleep dataset, 65% of rows repeat, so an ordinary split would
massively overstate how well the model generalises.

**Q120. How do you fix the duplicate problem?**
Grouped cross-validation. I hash each row (features plus target), and identical rows get the same group ID.
Then `StratifiedGroupKFold` (or `GroupKFold` for regression) keeps each group entirely in one fold, so a model is
never tested on a copy of a training row. When duplicates exist, I also compute the naive ordinary-KFold score
to show how inflated it would have been.

**Q121. What is StratifiedGroupKFold?**
A scikit-learn splitter that does two things at once: keeps all rows of a group in the same fold, and keeps the
class proportions roughly the same in every fold (stratification). Stratification matters for imbalanced targets,
so every fold has some of the rare class.

**Q122. Why balanced accuracy as the main metric?**
Balanced accuracy is the average recall across classes, so each class counts equally however rare it is. Plain
accuracy rewards always predicting the majority class. On the retail data, the best model has 77% accuracy,
lower than the baseline's 81%, but its balanced accuracy is 63% vs 50%, so it actually finds returns, which
accuracy hides.

**Q123. Explain that accuracy paradox again.**
If 81% of orders aren't returned, a model that always says "not returned" gets 81% accuracy but catches zero
returns, which is useless. A useful model catches some returns at the cost of a few false alarms, so its
accuracy can drop to 77% while being much more useful. Balanced accuracy (50% vs 63%) shows the real
improvement.

**Q124. What other metrics do you show?**
For classification: accuracy and macro-F1 next to balanced accuracy. Macro-F1 averages each class's F1, the
balance of precision and recall. For regression: R² (the share of variance explained) as primary, plus MAE (the
average absolute error, in the target's units) and RMSE (which punishes big errors more).

**Q125. How do you handle imbalanced classes?**
Class weighting. Logistic regression and gradient boosting use `class_weight="balanced"`, and the random forest
uses `"balanced_subsample"`, so mistakes on the rare class cost more. With 22% loan defaults, an unweighted
model can "win" by always predicting "no default". I also use balanced accuracy, and stratified folds.

**Q126. Why "balanced_subsample" for the random forest?**
It computes class weights within each tree's bootstrap sample instead of once for the whole dataset, which suits
bagging. Also, scikit-learn 1.9 rejected `class_weight="balanced"` for the forest with text labels in my setup,
while `balanced_subsample` worked. I found that while running the real loan data through the app.

**Q127. Why didn't you use SMOTE or oversampling?**
Class weighting achieves a similar effect without creating synthetic rows. It's simpler, works inside a plain
Pipeline, and doesn't risk oversampling leaking into the test folds. For a baseline tool, it's the most
robust choice; SMOTE would need imbalanced-learn and careful pipeline handling.

**Q128. What is permutation importance?**
For a trained model, you shuffle one column's values in the test data and measure how much the score drops. A
big drop means the model relied on that column. I compute it on held-out folds, so it reflects real predictive
value, not memorisation. It works for any model and on the original columns, not on one-hot dummies.

**Q129. Why permutation importance instead of the random forest's built-in importance?**
The built-in impurity importance is computed on training data, is biased towards columns with many unique
values, and only exists for tree models. Permutation importance works for every model on held-out data and
measures actual effect on the score. To keep it fast, I use 3 folds and up to 2,000 rows.

**Q130. How do you limit training time on big files?**
I sample at most 20,000 rows for ML, use at most 5 folds, use HistGradientBoosting (which bins features and is
fast on large data), keep the forest at 100 trees, and screen for leakage on a sample. Training runs in a
background thread with progress updates, so the UI stays responsive.

**Q131. What does the preprocessing pipeline look like exactly?**
A ColumnTransformer with two branches. Numeric: SimpleImputer(median) then StandardScaler. Categorical:
SimpleImputer(constant "(missing)") then OneHotEncoder(handle_unknown="ignore"). The whole thing is followed by
the model inside a Pipeline.

**Q132. Why median imputation and a "(missing)" category?**
The median is robust to outliers, unlike the mean. For categories, making "missing" its own label is fast and
keeps information, because whether a value is missing can itself predict the outcome. Both are learned inside
each fold.

**Q133. Why handle_unknown="ignore" in the one-hot encoder?**
A category can appear in a test fold that wasn't in that fold's training rows. Without "ignore", the encoder
would raise an error. With it, the unseen category becomes all zeros, which is the safe behaviour when the model
is used on new data too.

**Q134. Why scale features for tree models?**
Trees don't need scaling, but logistic and ridge regression do, and using one preprocessing setup for every model
keeps the comparison fair and the code simple. Scaling doesn't hurt the trees.

**Q135. What does the confusion matrix show?**
For classification, a table of true classes against predicted classes from cross-validated predictions. Each
cell counts the rows; the diagonal is correct. It shows which classes get confused, like Sleep Apnea predicted
as Insomnia, which a single score can't show.

**Q136. How do you make the training script reproduce the exact scores?**
The model-building code is written once as a string constant, `ML_CORE`. The engine executes that string to get
its functions, and the exported script contains the same string word for word, plus the chosen features. With
fixed random seeds, the script reproduces every leaderboard score to within 1e-6, and a test checks it.

**Q137. Isn't executing a code string risky?**
It's our own constant code, never user input, so there's no injection risk. The benefit is huge: a single source
of truth for both the app and the export, so they can't drift apart. It's marked in the code with a comment
explaining why.

**Q138. What does the app say when the model is weak?**
It says the truth: for example, "Accuracy does not beat the majority baseline. Moderate signal (+0.13 over
baseline)." If the best model doesn't beat the baseline at all, it says the data doesn't contain enough signal to
predict the target. That's more useful than a misleading score.

**Q139. Why don't you tune hyperparameters?**
For a fast, honest first answer, sensible defaults on strong models are enough; tuning usually adds only a few
points and takes much longer. Tuning also needs nested cross-validation to avoid optimistic scores. It's on the
roadmap, but it's not the main value of a first-pass tool.

**Q140. When are models marked "stale"?**
When the user changes the target or turns a cleaning step on or off after training. The results no longer match
the data, so the app shows them as stale and asks the user to retrain, instead of silently showing old numbers.

**Q141. How many folds when a class is very small?**
Every class needs at least as many distinct rows (groups) as there are folds. I compute the largest number of
folds up to 5 that satisfies this. If fewer than 2 folds are possible, I tell the user there isn't enough data
per class to evaluate a model honestly.

**Q142. Why don't you use deep learning?**
For tabular data, tree ensembles like gradient boosting usually match or beat neural networks, train in seconds
on a CPU, need little tuning and are easier to explain. Deep learning would add heavy dependencies and memory
use, which doesn't fit free hosting.

**Q143. What would you expect the models to find on the loan data?**
The EDA already shows that no single column is strongly linked to default; risk comes from combinations, like
high LTV plus a recent missed payment (31% default vs 21.7% overall). So I'd expect only a modest improvement over
the baseline, which is realistic for credit risk, where even modest discrimination is valuable at portfolio scale.
The app reports the improvement over the baseline honestly instead of showing a flattering accuracy.

**Q144. How would you put one of these models into production?**
Export the training script, fit on all the data, and save the pipeline with joblib. Because preprocessing is
inside the Pipeline, the same object handles raw new rows. Then serve it behind an API, monitor drift and
performance, and retrain on a schedule. Exporting the fitted model directly from the app is a roadmap item.

---

## 8. Ask: the question-answering engine

**Q145. How does Ask understand a question without an LLM?**
It builds a vocabulary from the dataset: column names and their words, category values and number labels. It
tokenises the question and matches words to columns and values, with fuzzy matching for typos. It also picks out
aggregation words (average, total), grouping words (by, each, per), question types (how many, what percentage,
which) and numeric conditions (over 40). Ordered rules then choose an intent.

**Q146. What intents does it support?**
Count, count by group, percentage per group (rate_by), average or other aggregate by group, single aggregate,
most common values, describe a column, relationship between two columns, what affects a column (drivers),
outliers, and data-level questions: missing values, duplicates, quality, overview, columns and models. Anything
else gets "I couldn't match that".

**Q147. Walk me through how "How many nurses have insomnia?" is answered.**
"nurses" matches the value "Nurse" in Occupation (singular/plural handled), and "insomnia" matches "Insomnia"
in Sleep Disorder. "How many" means count. The engine filters rows where Occupation is Nurse and Sleep Disorder
is Insomnia and counts them. It returns "I read this as: number of rows where…", the answer in three voices, the
pandas code, the SQL and follow-up suggestions.

**Q148. How do you handle typos in questions?**
With RapidFuzz: words that don't match exactly are compared with the vocabulary, and close matches above a
similarity threshold are accepted. So "ocupation" finds Occupation. The threshold is high enough to avoid
matching unrelated words.

**Q149. How do you show how the question was understood?**
Every answer starts with "I read this as: …" in plain words, like "Share of rows with Sleep Disorder is
'Insomnia', within each Occupation". If the engine misunderstood, the user sees it immediately, unlike a chatbot
that confidently answers a different question.

**Q150. What happens when it can't understand a question?**
It answers "I couldn't match that" and suggests questions it can answer, instead of guessing. Wrong answers
that look right are worse than no answer, especially for business users who'll act on them.

**Q151. How do you handle numeric conditions like "age over 40"?**
A parser finds comparison phrases (over, above, more than, at least, under, below, less than, equal to) next to
a number, and links them to the nearest numeric column mentioned. "age over 40" becomes Age > 40, which is used
as a filter in the computation, the pandas code and the SQL WHERE clause.

**Q152. What is the rate_by intent?**
"What percentage of each Occupation have Sleep Disorder Insomnia?" For each group, it computes the share of
rows meeting the condition, which is fairer than counts because groups differ in size. The headline compares the
highest and lowest groups with the overall rate, and ignores tiny groups (under max(5, 2%) rows). The SQL uses
`AVG(CASE WHEN … THEN 1.0 ELSE 0 END) * 100`.

**Q153. Why did you add rate_by?**
Testing the suggested questions showed that "What percentage of each X have Y?" was being answered with plain
counts per group. Counts mislead when groups have different sizes: 30 defaulters out of 100 is worse than 50 out
of 1,000. So I added a proper rate-per-group intent and made the question template require it.

**Q154. How do you handle number labels like "loan_default 1"?**
In the loan data, the target is 0/1. Originally, the parser skipped digit-only category labels, so "How many
records have loan_default 1?" was misread. Now, when a category column is mentioned and followed by a number that
is one of its labels, it becomes a value filter (loan_default = 1). The same applies to "Pclass 3" in Titanic-style
data.

**Q155. How are follow-up suggestions chosen?**
They're based on the answer, for example after a count with a filter, it suggests comparing with another
category or asking about a related column. On an empty chat, the starter questions are the same verified
questions as on the Overview.

**Q156. What does the answer contain?**
The intent, whether it succeeded, how it was understood, the answer in three voices, an optional chart (bars,
histogram, strength bars, class balance), an optional table, pandas code, SQL code, follow-up suggestions,
and, with filters on, which filters were used.

**Q157. How do you guarantee the shown pandas code is correct?**
Tests execute the pandas code from answers against the same data and check that it reproduces the number in the
answer. So the code isn't just illustrative; it's verified.

**Q158. Why is conversation history not used?**
Each question is answered on its own, so "and for doctors?" isn't understood. Supporting follow-ups needs
carrying context (the last intent, filters and columns) and resolving references, which is hard to do reliably
with rules. It's a listed limitation; dashboard filters partly cover the need, since they apply to every
question.

**Q159. How does Ask work with dashboard filters?**
The engine makes a copy of itself over only the filtered rows, keeping the full vocabulary so every label is still
understood, and re-profiles that subset. The answer says "only rows where Gender is 'Male' and Age ≥ 40 (75 of 374)",
the pandas code starts with the filter line, and the SQL is wrapped in a filtering CTE.

**Q160. Which answers ignore filters, and why?**
Answers about the file itself (quality, overview, columns, models and help) describe the whole file, so the
answer says "for the whole file (filters don't change this)". Being explicit avoids users thinking the quality
score was recalculated for their filter.

**Q161. How do you avoid recomputing for every question?**
The engine is cached per analysis result and model result. Its EDA-prepared data, its suggested questions and
the last filtered sub-engine are cached too, so repeated questions with the same filters reuse the work. On the
233k-row file, filtered questions answer in well under a second.

**Q162. How is a question handed from the Overview to Ask?**
Clicking a suggested question stores it in sessionStorage and navigates to Ask. When Ask opens, it reads the
pending question, removes it, and sends it once. A React ref guards against StrictMode running the effect twice
in development, which would otherwise ask the question twice.

**Q163. Is the chat history saved?**
Yes, per report, in the browser tab's sessionStorage, so it survives moving between sections and reloads, but
is private to that tab and cleared when the tab closes. Nothing is stored on the server.

**Q164. How would you add a new intent?**
Add parsing cues if needed, add a rule in the dispatch order, write the intent method that computes with pandas
and returns the answer in three voices with code and SQL, then add tests: the pandas code reproduces the number,
and the SQL matches in DuckDB. If it should appear in suggested questions, add a template with that intent.

**Q165. What are the limits of rule-based parsing?**
It handles the common question shapes well but not unusual phrasing, nested logic ("customers who ordered
more than average"), or follow-ups. An LLM would cover more phrasings. My plan would be to use a small model only
to translate the question into a structured instruction for the same engine, so numbers stay computed and
tested.

**Q166. How would you evaluate the Ask engine's accuracy?**
Build a labelled set of questions per dataset with the expected intent and answer, and measure intent accuracy
and answer correctness. The suggested-question tests are a start: they check the intent for every generated
question on several datasets, including one the engine has never seen.

---

## 9. SQL

**Q167. Why does Ask show SQL as well as pandas?**
Analysts and BI tools speak SQL. Users can paste the query into PostgreSQL, Superset, Metabase or pgAdmin and
run it on the database copy of their data. It teaches SQL in Learn mode, and it's the foundation for a future
large-file mode that runs queries directly on big files.

**Q168. What dialect is the SQL?**
Standard SQL that runs in both DuckDB and PostgreSQL. Identifiers use double quotes (so "Sleep Duration" with a
space works), CASE expressions instead of FILTER, PERCENTILE_CONT for medians, STDDEV_SAMP for standard
deviation, and the table is called `data`.

**Q169. How do you test that the SQL is correct?**
Every SQL query shown in an answer is executed in DuckDB, an in-process SQL database, against the same pandas
DataFrame, and the result must match the pandas answer. DuckDB can query a pandas DataFrame directly, which makes
these tests simple and fast.

**Q170. What is DuckDB?**
An in-process analytical SQL database, like SQLite but built for analytics. It runs inside Python, reads pandas
DataFrames, Parquet and CSV directly, and uses columnar, vectorised execution, so it's very fast. It can also
process files larger than memory, which is why it's my plan for big files.

**Q171. How do you quote identifiers and values safely?**
Identifiers are wrapped in double quotes, with any embedded double quote doubled. String values are wrapped in
single quotes, with embedded single quotes doubled. Numbers are written plainly. This avoids broken SQL with odd
column names and prevents injection through data values.

**Q172. How do pandas filters and SQL WHERE conditions stay consistent?**
A `Where` helper builds conditions from the same filters, using the DataFrame's dtypes. Boolean columns are
compared as real booleans in SQL, numeric category columns (0/1) as numbers, and text as strings. That's needed
because pandas compares text labels while SQL compares typed values.

**Q173. Show the SQL for a percentage-per-group question.**
`SELECT "Occupation", AVG(CASE WHEN "Sleep Disorder" = 'Insomnia' THEN 1.0 ELSE 0 END) * 100 AS percent,
COUNT(*) AS rows FROM data WHERE "Occupation" IS NOT NULL GROUP BY "Occupation" ORDER BY percent DESC;`
Averaging a 1/0 flag gives the share, a common SQL trick.

**Q174. How do you write a median in SQL?**
`PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY "column")`. It's standard SQL supported by PostgreSQL and DuckDB.
MySQL doesn't support it, which is one reason I target PostgreSQL-compatible SQL.

**Q175. How do "which group has the highest average" questions translate to SQL?**
A GROUP BY with AVG, ordered descending, and a HAVING clause to drop tiny groups, matching the minimum group
size the pandas answer uses. The tests check that the HAVING version returns the same top group as pandas.

**Q176. How does the filtered SQL work?**
I wrap the query: `WITH data AS (SELECT * FROM data WHERE <filters>) <original query>`. Inside the CTE, `data`
refers to the real table; after it, the name `data` means the filtered rows. So any query, however complex,
runs on the filtered rows without being rewritten. I tested this behaviour in DuckDB, and PostgreSQL works the same
way for non-recursive CTEs.

**Q177. How do you show outliers in SQL?**
A CTE computes Q1 and Q3 with PERCENTILE_CONT, then the main query selects rows below Q1 − 1.5 × IQR or above
Q3 + 1.5 × IQR. It's the same rule as the pandas code and the app.

**Q178. Can every answer be expressed in SQL?**
Most can: counts, groupings, rates, aggregates, top values, quartiles, outliers, missing values, duplicates and
correlations. Some can't sensibly: the "what affects X" drivers use Cramér's V and eta, which aren't standard SQL
functions, so those answers show pandas only.

**Q179. How did SQL help with your Superset learning?**
Superset is built on SQL: charts are SQL queries on database tables. Having the app produce clean, tested SQL
shows how each answer maps to a query a BI tool would run, and the Explore filters mirror Superset's native
filters, which become WHERE clauses.

**Q180. How would you run the whole app on a 1.9 GB file?**
Not by loading it into pandas. I'd use DuckDB to query the CSV or Parquet file directly, out of core, reusing
my SQL generator for counts, groupings and filters, and only pull small aggregated results into pandas. EDA and
ML would work on a sample. That's the planned large-file mode.

---

## 10. Dataset description and suggested questions

**Q181. How does the app write "what this data is about"?**
It combines facts it already computed: a guess of what one row is (loans, people, orders, trips…), the number of
rows and columns, the columns grouped into themes, the outcome and its class split, the date span and the quality
verdict. For the loan data: "This dataset has 233,154 loans, each described by 40 pieces of information. It covers
money…, credit history…, identity documents… The key outcome is loan_default: 0 (78%), 1 (22%)."

**Q182. How do you guess what a row represents?**
With keyword lists per entity. Loan words (loan, ltv, disbursed, emi…), trip words (pickup, fare, trip…), order
words, patient words and so on are matched against the file name and column names. An entity needs at least two
matching columns. If nothing matches, it says "records".

**Q183. How do you group columns into themes?**
Each theme (personal details, health, money, credit history, time, location, products, identity documents, trip
details) has keywords, and each column joins the first theme whose keywords match its name. The rest go into
"other details". The Overview shows the themes as badges with the column names on hover.

**Q184. How are the suggested questions generated?**
From templates filled with the dataset's own vocabulary: "What affects {target}?", "What percentage of each
{category} have {target} {rare class}?", "Which {category} has the highest average {number}?", "Relationship
between {A} and {B}", "Distribution of {number}", "Most common {category}", and data-quality questions. Column
choices come from the analysis: the strongest drivers, the most striking group, the strongest pairs.

**Q185. How do you make sure every suggested question works?**
Each candidate is run through the real Ask engine, and it's kept only if Ask answers it successfully *and* with
the intended kind of answer. For example, the percentage-per-group template must come back as the rate_by
intent. Questions that fail or come back as a different kind of answer are dropped.

**Q186. Why check the intent and not just whether it answered?**
Because an answer can succeed but be the wrong kind. Early on, "How many records have loan_default 1?" was
"answered" with a general description of the column, which was technically a valid answer but not to that
question. Checking the intent caught that, and led me to fix the parser.

**Q187. How do you stop the questions from being repetitive?**
Three ways. Near-duplicate columns (strength ≥ 0.9 with one already used, like Systolic vs Diastolic BP) are
skipped. Categories with three or more labels come before yes/no flags, because they make more interesting
comparisons. And questions are de-duplicated by intent and meaning. At most 15 are kept.

**Q188. How would this work on a dataset the app has never seen?**
Nothing is hard-coded per dataset. The vocabulary, target, drivers, relationships and best finding are all
computed from the uploaded file, the templates are filled with them, and each question is verified. A test
generates questions for a made-up messy file and checks that every one is answered.

**Q189. What categories of questions are there?**
Outcome (about the target), comparing groups, how things relate, exploring the data, and data quality. The
Overview groups them under those headings.

**Q190. How long does question generation take?**
About 0.2 to 1.7 seconds on the test datasets, since each candidate is answered once. The result is cached per
analysis, so it's computed once, and the Overview loads it in the background with a spinner.

**Q191. What happens if a dataset has no target?**
The outcome questions are skipped, and the others still work: comparisons between categories and numbers,
relationships, distributions, most common values and quality questions.

**Q192. Why put the questions on the Overview page?**
Most users don't know what to ask a new dataset. Showing questions the data can answer turns a blank page into a
guided exploration, and because every question is verified, the first click always gives a real answer, which
builds trust in the tool.

**Q193. How does a click on a question become an answer?**
The Overview stores the question in sessionStorage and navigates to Ask. Ask reads it on arrival, removes it so
it isn't asked twice, and sends it to the API. The answer appears with its chart and code.

**Q194. How would you improve question generation?**
Rank questions by how surprising their answers are, add time-based questions when there's a date (trends by
month), personalise by mode (more modelling questions in Analyst mode), and learn from which questions users
actually click.

---

## 11. Filters and the Explore dashboard

**Q195. What are dashboard filters, and why did you add them?**
Filters let you narrow every chart and number to a subset, like "female, aged 30–50". I modelled them on Apache
Superset's native filters because slicing data is how analysts actually explore: comparing a segment with the
whole population reveals patterns that overall numbers hide.

**Q196. What kinds of filters are there?**
Value filters for categories (pick labels with checkboxes and counts, with search for long lists), range filters
for numbers (from/to), and date ranges (from/to, the end day counted in full). Small-number columns like
ratings 1–5 use checkboxes, because picking values reads better than a range there.

**Q197. How are multiple filters combined?**
With AND: a row must pass every filter. Within one value filter, the picked labels are combined with OR (Region
North or South). That's the same logic as Superset and most BI tools.

**Q198. How do filters handle missing values?**
A row with a missing value in a filtered column is excluded, because it can't be confirmed to meet the
condition. pandas comparisons with missing values are false, and SQL comparisons with NULL aren't true, so both
behave the same, which the tests confirm.

**Q199. How does a filter become code?**
Each filter produces three things together: a pandas boolean mask that the app computes with, a readable pandas
expression shown to the user, and a SQL condition. For example, Age 30–50 becomes `(df['Age'] >= 30) &
(df['Age'] <= 50)` and `"Age" >= 30 AND "Age" <= 50`.

**Q200. How do you prove the three versions agree?**
Tests apply many filter combinations (values, booleans, small-number labels, numeric ranges, date ranges and
mixtures) and check that the mask count, the count from evaluating the shown pandas code, and the count from
running the SQL in DuckDB are identical.

**Q201. How do date ranges include the whole end day?**
A date filter "to 2025-03-31" is applied as "before 2025-04-01". If you compared with 2025-03-31 00:00, records
later that day would be dropped. A test checks March filters include every March row.

**Q202. What's on the Explore dashboard?**
Four key numbers: the rows matching, the outcome rate (like % defaulted), and the averages of the top numeric
drivers. Each is compared with the whole file with ▲/▼ differences. Below them are up to 8 charts: the outcome
first, then a timeline if there's an event date, then the most important columns as bar charts or histograms.

**Q203. How do you choose which charts to show?**
Columns are ranked by how strongly they drive the outcome. Near-copies of an already-chosen column are skipped,
birth dates are kept out of the timeline slot because they say little over time, and the list is capped at 8 so
the dashboard stays readable.

**Q204. How does the timeline choose day, month or year?**
From the date span: per day for spans of 2 months or less, per month up to 3 years, and per year beyond that. If
there are more than 48 periods, it shows the latest 48.

**Q205. What is cross-filtering, and how does it work in your app?**
Clicking a chart element filters the whole dashboard by it, like in Superset. Clicking the "Nurse" bar adds
"Occupation = Nurse" to the filters, and every number and chart updates. Clicking it again removes it. Clicking a
month on the timeline filters to that month's dates.

**Q206. Why do filters need an "Apply" button?**
Like Superset, edits in the panel are a draft until you apply them, so the dashboard doesn't recompute on every
checkbox or keystroke while typing a range. Cross-filter clicks apply immediately because they're single,
deliberate actions.

**Q207. Where are filters stored?**
In the browser's sessionStorage, per report, so they survive moving between sections and page reloads but are
private to that tab. A React context shares them with Explore, Ask and the data preview.

**Q208. Which parts of the app use the filters?**
Explore, Ask (answers and code use only the filtered rows) and Data → Preview (only matching rows, cleaned data
only). Insights, relationships and models always describe the whole file, and the UI says so.

**Q209. Why don't Insights and Models use the filters?**
Insights involve many statistical tests and models need training, so recomputing them on every filter change
would be slow and could give unstable results on small subsets. Keeping them whole-file keeps them reliable;
for segment questions, Ask and Explore are fast and filter-aware.

**Q210. You had a performance problem with filters. What was it?**
On the 233,154-row loan file, each filter change took 5–6 seconds. Profiling with cProfile showed the
near-duplicate-column check was being recomputed for every column (36 times instead of once), and each lookup
scanned a list of all column pairs. I computed it once, indexed the pairs in a dictionary and cached the filter
options. A filter change now takes about 0.5 seconds.

**Q211. How did you find that bottleneck?**
I timed each piece separately (filter options, applying the mask, re-profiling, building the dashboard) and then
ran cProfile on the slow function, sorted by cumulative time. It pointed straight at `_strength` being called
about 20,000 times. Measure first, then fix, instead of guessing.

**Q212. How do filter options work for columns with many values?**
Value lists come with counts, sorted by frequency. Columns with more than 200 distinct labels aren't offered as
value filters, since they're usually IDs or free text. Identifiers and free text are excluded. The options are
computed once per analysis and cached.

---

## 12. Exports: code, notebook, report, PowerPoint

**Q213. What can users export?**
A PowerPoint deck, a runnable Jupyter notebook, a self-contained HTML report (which can be printed to PDF), the
cleaned data as CSV or Excel, the cleaning script, and the model training script.

**Q214. What's in the PowerPoint deck?**
A 16:9 deck: a title, an executive summary, about the data, data quality and what was fixed, one slide per key
finding, what drives the outcome, which model works best (comparison chart and table), what the model relies on
(importance and a confusion matrix), recommended next steps, and an appendix with the method and a data
dictionary.

**Q215. What are "action titles"?**
Slide titles that state the conclusion instead of the topic. "Salespersons are 4× more likely to have insomnia"
instead of "Occupation analysis". It's a consulting practice: a manager can read only the titles and get the
story.

**Q216. Why native PowerPoint charts instead of images?**
Native charts keep their data inside the file, so users can restyle them, change colours to match their brand,
or edit the numbers. Images can't be edited and look blurry when resized. python-pptx creates real chart
objects.

**Q217. What are the speaker notes for?**
Every slide has a short script of what to say, so a business user can present the deck without preparing.
It also explains the numbers in plain language for whoever reads the deck later.

**Q218. How do you make sure the deck doesn't present misleading findings?**
Leaky columns (like Refund Amount) are never shown as findings or recommendations. Recommendations are
rule-based from the numbers and labelled as suggestions. If the model doesn't beat the baseline, the deck says
so.

**Q219. How is the notebook generated?**
With nbformat. It contains Markdown cells in the chosen voice and code cells that load the data, apply the
cleaning steps, reproduce the EDA and train the models. A test executes the notebook cell by cell in all three
modes and checks its data and scores match the app's.

**Q220. Why a notebook export?**
Data scientists want to continue in their own environment. The notebook is a reproducible starting point that
documents every step, so the app's work can be checked, extended and shared, instead of ending in a black box.

**Q221. How is the HTML report self-contained?**
All CSS is inline and charts are inline SVG, with no external files and no JavaScript, so it opens anywhere,
can be emailed and prints to PDF cleanly. It's served with a strict `default-src 'none'` Content-Security-Policy,
and all text from the uploaded file is HTML-escaped.

**Q222. Why does the report have no JavaScript?**
Security and portability. The report contains text from user-uploaded files; without scripts and with escaping,
a malicious cell value can't run code in someone's browser (no XSS). It also prints and archives reliably.

**Q223. How does the cleaning script reproduce the data exactly?**
It's built from the same operation objects the app applied, each writing its own pandas code. A test runs the
script on the original file and compares the result with the app's cleaned DataFrame using
`pd.testing.assert_frame_equal`, which checks values, dtypes and the index.

**Q224. How does the Export menu download files reliably?**
I fetch each file as a blob and trigger the download from it, and close the menu with a short delay. Closing the
menu immediately had cancelled downloads in some browsers, a bug I found during browser testing.

**Q225. Which export do business users like most?**
The PowerPoint, because it's ready to present: action titles, editable charts, speaker notes and a recommended
next steps slide. It turns the analysis into something they can take straight into a meeting.

**Q226. How do you test the deck?**
Tests build decks for the sample datasets and check the structure (slide order and titles), that charts are
native chart objects, that every slide has speaker notes, and that leaky columns never appear as findings. I
also rendered slides to images to check the layout visually.

---

## 13. Backend and API design

**Q227. Why FastAPI?**
It's fast, async-capable, type-safe through Pydantic models, and generates interactive API docs automatically at
`/docs`. Request validation comes from type hints, which reduces boilerplate and catches bad input with clear
422 errors.

**Q228. Why does the upload return 202 instead of 200?**
202 Accepted means "received, processing in the background". The analysis can take seconds or more, and holding
the HTTP request open that long is fragile. The client gets a session ID immediately and follows progress
through events or polling.

**Q229. How do background jobs work?**
A small thread pool (`JobRunner`) runs analyses and model training. Each job updates the session's status,
progress and message as it goes. The number of worker threads is configurable: 2 by default, 1 on free hosting to
save memory.

**Q230. Why threads and not Celery or a task queue?**
For a single-container app, a thread pool is enough and needs no extra infrastructure (no Redis or broker). The
heavy work is in NumPy, pandas and scikit-learn, which release the GIL for much of their computation. A task
queue would be the next step if analyses needed to run on separate machines.

**Q231. What are Server-Sent Events, and why use them?**
SSE is a simple one-way stream from server to browser over HTTP. The server pushes "progress" events, then
"done" or "failed". It's simpler than WebSockets for one-way updates, works through proxies and reconnects
automatically. If it fails, the frontend falls back to polling the status endpoint.

**Q232. How are sessions stored?**
Each session has a random 32-character hex ID and a folder with the uploaded file and `session.json`, which
holds the user's choices (cleaning toggles, target). Results are kept in memory for up to 20 recent sessions;
the least recently used finished session is evicted first and reloaded from disk when needed.

**Q233. What happens to a session after a server restart?**
The analysis is deterministic, so I don't store the results, only the file and the choices. When the session is
next opened, it's recomputed in the background and gives exactly the same result. That keeps storage tiny and
avoids versioning stored results.

**Q234. How are old sessions cleaned up?**
Sessions older than `SESSION_TTL_HOURS` (24 by default, 6 on Render) are deleted at startup and periodically after
that. That limits disk use and means uploaded data doesn't stay on a public server.

**Q235. How do you validate session IDs?**
With a regex for exactly 32 hexadecimal characters before touching the disk. Unknown or malformed IDs get a 404.
Combined with random IDs and never using the uploaded file name as a path, this prevents path traversal.

**Q236. What HTTP status codes does the API use?**
200 for normal responses, 202 for started jobs, 204 for deletes, 404 for unknown sessions or paths (including a
catch-all for unknown /api routes, so mistakes don't fall through to the frontend), 409 when the analysis isn't
ready yet, and 422 with a readable message for invalid input, like a bad filter or a question over 500 characters.

**Q237. How does the API handle filters in a GET request?**
The rows endpoint takes the filters as a JSON string in the `filters` query parameter, validated with Pydantic's
TypeAdapter. Invalid JSON or invalid filters return 422. The chat and explore endpoints take filters in the POST
body as Pydantic models.

**Q238. What is cached on the server?**
The Ask engine per (analysis result, model result), which is rebuilt only when either changes; the suggested
questions; the filter options; the EDA-prepared frame; and the last filtered sub-engine. Each is computed once and
reused, which keeps repeated requests fast.

**Q239. How do you avoid two analyses of the same session running at once?**
Each session has its own lock. Submitting an analysis checks, under that lock, a "job active" flag and the
status, and returns early if a job is already queued, running or finished. Changes like toggling a cleaning step
or choosing a target also run under the session's lock, so two changes can't corrupt the same result.

**Q240. How is configuration handled?**
A Settings object reads environment variables with sensible local defaults: port, data folder, upload limit,
session TTL, worker threads, sessions kept in memory and CORS origins. The same image runs locally, in Docker and
on Render, with only environment variables changing.

**Q241. How does FastAPI serve the frontend?**
In production, the React app is built to static files, and FastAPI serves them along with the API from one
process: `/api/...` for the API, everything else for the app. One container, one origin, no CORS setup needed.

**Q242. What's the API for switching a cleaning step?**
PATCH `/api/sessions/{id}/plan/{op_id}` with `{"enabled": true/false}`. The server saves the choice, re-runs
the analysis from cleaning onwards and returns the updated analysis. POST `/plan/reset` restores the defaults.

**Q243. How would you add authentication?**
Add user accounts (for example OAuth through a provider or FastAPI's security utilities with JWT tokens), store
sessions per user in a database, and check ownership on every session endpoint. Right now, anyone with a session
link can open it, which is acceptable for a demo but not for sensitive data.

**Q244. How would you scale the backend for many users?**
Move sessions and results to shared storage (object storage plus a database), run analyses on a task queue with
separate worker machines, put several API instances behind a load balancer, and add rate limits. For large files,
use DuckDB out of core and sampling.

---

## 14. Frontend

**Q245. What's the frontend stack?**
React 18 with TypeScript, built with Vite, styled with Tailwind CSS 4, and TanStack Query for server state. Charts
are custom CSS/SVG components. It's a single-page app served by FastAPI in production.

**Q246. Why TanStack Query?**
It handles server state: caching, background refetching, loading and error states, de-duplicating requests, and
keeping previous data while new data loads (useful for filters and paging). Without it, I'd write a lot of
useEffect and loading-state code by hand.

**Q247. Why TypeScript?**
The API returns large, nested JSON (analysis, answers, dashboards). Types for every shape catch mistakes at
build time, such as a renamed field, and make refactoring safe. The build fails if types don't match.

**Q248. Why hash routing (`#/s/<id>/explore`)?**
Hash routes work on any static host with no server rewrite rules, and links can still be shared and bookmarked.
The route includes the session ID, the section and an optional sub-section, like `#/s/<id>/data/health`.

**Q249. How did you redesign the navigation?**
It went from nine tabs across the top to a left sidebar with six sections: Overview, Ask, Explore, Insights,
Models and Data. Data combines what were separate Columns, Cleaning, Data and Code tabs, and Relationships moved
under Insights. Old links are mapped to the new sections so nothing breaks.

**Q250. How does the layout work on phones?**
On large screens, the sidebar is a sticky left column. On small screens, the same navigation becomes a horizontal
scrolling row and the content stacks below it. Browser tests check there's no sideways overflow at 390 px wide.

**Q251. How are the three modes implemented?**
The API returns every text in all three voices as an object (learn, analyst, business). A preferences context
holds the chosen mode, saved in localStorage, and components pick the right text. Some components also show or
hide detail by mode, such as code in Learn and Analyst modes only.

**Q252. How are charts drawn?**
As CSS flex bars and percentage-based SVG, with no JavaScript measuring of the container. They always fit their
space, resize without re-rendering, and stay light. They use a colour-blind-safe categorical palette with legends
and table views for accessibility.

**Q253. Why not use a chart library like Chart.js or Recharts?**
Most charts here are bars, histograms and simple lines, so custom components are small, fast and fully
consistent with the design tokens, including dark mode. A library would add bundle size and styling work, and
canvas-based charts are harder to make accessible.

**Q254. How do light and dark themes work?**
Colours are CSS variables (design tokens) with light and dark values, and Tailwind classes use those
variables. Switching the theme changes the variables, so every component, including the charts, follows
automatically.

**Q255. What is an error boundary, and why use one?**
A React component that catches rendering errors in its children and shows a fallback instead of a blank page.
If one view crashes on unexpected data, the rest of the app keeps working.

**Q256. How is accessibility handled?**
Semantic elements (nav, buttons, labels), ARIA attributes like `aria-current` for the active section and
`aria-pressed` for toggle bars, labels for inputs, a live region for new chat answers, keyboard-usable controls
and colour-blind-safe colours. Charts have text alternatives through tables or titles.

**Q257. How does the filter panel keep a draft?**
It copies the applied filters into local state. Edits change only the draft, and "Apply" is enabled only when the
draft differs from what's applied. When filters change elsewhere, like a cross-filter click or Clear, the draft
syncs from the applied filters.

**Q258. What was the React StrictMode issue?**
In development, StrictMode runs effects twice to catch side-effect bugs. The effect that auto-asks the question
from the Overview would have sent it twice. I guarded it with a ref so it runs exactly once, and removed the
pending question from storage before sending.

**Q259. What bug did you find with effects returning Promises?**
An effect called `scrollIntoView` as a concise arrow function, which in newer browsers returns a Promise. React
treats an effect's return value as a cleanup function, so returning a Promise caused an error. Wrapping the body
in braces so it returns nothing fixed it.

**Q260. How is the bundle size?**
About 294 KB of JavaScript before compression (about 90 KB gzipped) and 34 KB of CSS, because of no heavy
chart library and Vite's tree-shaking. It loads quickly even on slow connections.

**Q261. How does the data preview page through rows?**
The rows endpoint takes an offset and a limit (50 per page) plus optional filters, and returns the page with the
total count and dtypes. TanStack Query keeps the previous page visible while the next loads, and a filter change
resets to page 1.

**Q262. How do you test the frontend?**
Vitest unit tests for formatting, summaries and colour scales, the TypeScript type-check in the build, and
Playwright browser checks of real user flows: clicking a question to get an answer, applying filters,
cross-filtering, checking Ask uses filters, reloads keeping state, phone layout, and no console errors.

---

## 15. Testing

**Q263. How many tests are there, and what do they cover?**
172 backend tests in 15 files cover ingest, schema, cleaning, profiling, EDA, insights, ML, chat, SQL, questions,
filters, exports, the deck, the API, real-world files and production settings. There are 18 frontend unit tests,
and Playwright scripts check the main flows in a real browser.

**Q264. What's the most valuable kind of test in this project?**
"Generated code must reproduce the app": the cleaning script rebuilds the data exactly, the training script
reproduces scores, the notebook runs in all three modes, Ask's pandas code reproduces its numbers, and its SQL
matches pandas in DuckDB. They prove that what users copy actually works.

**Q265. How do you test with realistic messy data?**
A synthetic retail dataset with planted problems (typos, placeholders, currency, percentages, stray spaces,
duplicates and a leaky column) checks each one is detected. Real files (Sleep Health, and an Indian vehicle-loan
file with 233k rows) check real-world quirks, like credit grades that must not be merged and number labels in
questions.

**Q266. How do you test the API?**
With FastAPI's TestClient and an isolated temporary storage folder. Tests create sessions from samples, wait until
they're ready, and check endpoints: status, analysis, toggles, target, chat, questions, filters, explore, rows with
filters, exports, error codes like 404, 409 and 422, and deletion.

**Q267. How do you make the tests fast?**
Expensive analyses are module-scoped fixtures, built once and shared by many tests. Samples are small, and the
ML and EDA limits apply. The full backend suite runs in about two minutes.

**Q268. How do you test something random like ML?**
Every random step uses a fixed seed: the samplers, cross-validation shuffles and the models. So results are
deterministic, and tests can compare exact scores, like the training script matching the app within 1e-6.

**Q269. Did tests catch any real bugs?**
Several. The question-verification tests showed a percentage question answered with counts, which led to the
rate_by intent. Real-data tests found the random forest's class_weight problem with text labels, and a quality
score showing 100 for imperfect data. Browser tests found the export menu cancelling downloads.

**Q270. How did you handle tests that broke for good reasons?**
When I added class weighting, models on imbalanced data improved, and some tests that expected weak models
failed. I checked that the improvement was real and correct, then updated the tests to the new expected
behaviour. A failing test is a question, not automatically a bug.

**Q271. What's CI doing?**
GitHub Actions runs on every push: the backend tests on Python 3.12, the frontend tests and production build on
Node 22, and a Docker build with a smoke test that starts the container, checks the health endpoint and the
page, and starts a sample analysis.

**Q272. Why a Docker smoke test?**
Unit tests can pass while the container is broken: a missing file in the image, a wrong path to the frontend
build, or a missing dependency. Starting the real image and hitting real endpoints catches packaging problems
before deployment.

**Q273. What's a test you'd add next?**
A property-based test for filters (random filter combinations must always match between pandas and SQL), a
labelled benchmark of questions for the Ask engine, and performance tests on large files so a slowdown like the
5-second Explore problem is caught automatically.

**Q274. How do you test the PowerPoint?**
Tests open the generated deck with python-pptx and check the slide order, action titles, that charts are native
chart objects, that every slide has speaker notes, and that leaky columns never appear as findings.

**Q275. How do you test the notebook?**
The notebook is executed cell by cell with a Jupyter kernel in all three modes, and its cleaned data and model
scores are compared with the app's. That catches broken code cells and any drift between the app and the export.

**Q276. What's your testing philosophy?**
Test behaviour users rely on, not implementation details. The strongest tests compare two independent paths
that must agree, like pandas vs SQL, app vs exported script, or mask vs shown code. Then add a regression test for
every real bug found.

---

## 16. Deployment, security and scale

**Q277. How is the app deployed?**
As one Docker image built in two stages: a Node stage builds the React app, then a slim Python stage installs the
backend, copies in the built frontend and runs FastAPI as a non-root user. It can be deployed on Render with
the included blueprint, or on any container platform.

**Q278. What's a multi-stage Docker build, and why use it?**
A Dockerfile with several FROM stages, where later stages copy only what they need from earlier ones. The final
image contains the Python app and the built static files, but not Node, npm or the frontend source, so it's
smaller and has fewer security risks.

**Q279. Why run as a non-root user?**
If an attacker found a way to run code inside the container, a non-root user limits what they can do. It's a
standard container security practice.

**Q280. What does the Render blueprint configure?**
A Docker web service on the free plan, a health check at `/api/health`, auto-deploy on push, a 25 MB upload limit,
a 6-hour session TTL, 1 worker thread and 8 sessions in memory, all tuned for 512 MB of memory.

**Q281. What are the free hosting limits, and how did you handle them?**
512 MB of memory, sleeping after about 15 minutes idle (with a 30–60 second cold start) and a temporary disk.
I set one worker thread, few in-memory sessions, a smaller upload limit and short TTLs. Uploads are meant to be
temporary anyway, so the temporary disk is fine.

**Q282. Can you deploy while keeping the code private?**
Yes. Render can deploy from a private GitHub repository: you give Render access to that one repo, and visitors get
a link to the running app while the code stays private.

**Q283. What security measures are in place?**
A non-root container, upload size limits, random session IDs validated by regex, the uploaded file name never used
as a path, automatic deletion after the TTL, a strict Content-Security-Policy (`script-src 'self'`, no inline
scripts), reports with `default-src 'none'`, HTML escaping of all uploaded text, and SQL quoting.

**Q284. What's Content-Security-Policy?**
An HTTP header that tells the browser which sources of scripts, styles and other content are allowed. With
`script-src 'self'` and no inline scripts, even if an attacker injected HTML, the browser wouldn't run their
script. It's a strong defence against XSS.

**Q285. What are the privacy considerations?**
Data is processed on the server, never sent to third parties (no LLM API), and deleted after the TTL. There are no
accounts, so anyone with a session link could open it. For a public demo, I'd tell users not to upload sensitive
data; for real use, I'd add authentication and encryption at rest.

**Q286. How large a file can it handle?**
The engine reads files up to 100 MB in memory; the public container is limited to 25 MB. EDA samples 50,000 rows
and ML 20,000 rows, so wide, large files like the 233k-row, 41-column loan data work (about 30 seconds). A 1.9 GB
file would need the planned DuckDB large-file mode.

**Q287. How would you handle a 1.9 GB file like the NYC taxi data?**
Don't load it into pandas. Convert it to Parquet or query the CSV directly with DuckDB, which processes data in
chunks and can handle files larger than memory. Compute counts, groupings and filters as SQL with my existing
generator, and run EDA and ML on a sample of maybe 200,000 rows. Show users that results are based on a sample.

**Q288. What would you monitor in production?**
Request latency and error rates per endpoint, analysis and training durations, memory use (free tiers are tight),
queue length of background jobs, upload sizes, and failure reasons from ingest. Plus a health check and alerts.

---

## 17. Design decisions, trade-offs and what's next

**Q289. What's the biggest trade-off you made?**
No LLM. It makes every answer trustworthy, testable, free and private, but Ask understands fewer phrasings and
can't do follow-ups. I accepted that and made the limits visible: it shows how it read the question and says when
it can't match one, instead of guessing.

**Q290. If you added AI, how would you do it safely?**
Use a small model only as a translator: when the rules can't match a question, the model turns it into a
structured instruction (intent, columns, filters) using only the question and the column names, never the data.
The app validates that instruction and runs it with the same tested engine, so numbers are never generated by the
model. Locally that could be a small Ollama model; on a server, an API or turned off.

**Q291. Why didn't you use a database?**
The app analyses one uploaded file at a time, and sessions are temporary. Keeping the file on disk plus a small
JSON file, and recomputing deterministically, is simpler to run and deploy. A database becomes worth it with user
accounts, saved projects or connections to company data.

**Q292. What would you do differently if you started again?**
Design the Ask engine and the SQL generator together from day one, since SQL came later and every intent needed
updating. Add performance tests on a large file early, which would have caught the Explore slowdown sooner. And
plan the navigation around user tasks from the start instead of one tab per feature.

**Q293. How did you decide what to put on the Overview?**
I asked: what does someone need to know first about a new dataset? What it's about, whether it's trustworthy
(quality and warnings), what they can ask, and the top findings. Everything else moved to its own section, so the
first screen is short and useful instead of a wall of statistics.

**Q294. How do you balance automation and user control?**
Automate what's safe and well-evidenced, suggest what's risky, explain everything, and let users switch anything
off. For example, high-confidence merges happen automatically, while dropping duplicates is a suggestion. Users
also choose the target and filters.

**Q295. How do you know the explanations are good for non-technical users?**
Business mode avoids jargon and states the conclusion first, with numbers in context ("21% overall"). I reviewed
the text on real datasets in all three modes and rewrote anything that needed statistics knowledge. Getting
feedback from real business users is a next step.

**Q296. What did you learn from this project?**
Technically: the pitfalls in real data, honest model evaluation (leakage, duplicates, imbalance), statistics for
mixed data types, SQL and query semantics, API design with background jobs, and React state management. More
generally: test by comparing independent paths, measure before optimising, and design for the user's first
question, not for the feature list.

**Q297. What was a surprising finding in the data?**
In Sleep Health, 65% of rows are duplicates, which suggests the dataset was synthetically expanded. Most
tutorials on that dataset don't mention it, yet it inflates naive model scores. In the loan data, no single
column predicts default well, but combinations do: high LTV plus a recent delinquency means a 31% default rate,
versus 9.5% for salaried borrowers with low LTV and top credit scores.

**Q298. How would a company use this?**
As a first-pass tool for every new dataset: analysts get cleaned data, insights and code in seconds, business
users get answers and a deck, and data scientists get an honest baseline to beat. The exported scripts and
notebooks move the work into the company's own pipelines.

**Q299. What's on your roadmap?**
A DuckDB large-file mode for multi-gigabyte files; optional AI help in Ask as a translator only; saved dashboards
and shareable filter links; time-series analysis; user accounts and database connections; and model explanations
for individual predictions (SHAP), hyperparameter tuning and model export.

**Q300. Why should we hire you, based on this project?**
It shows I can take a product from idea to deployment: data engineering, statistics, honest machine learning,
API design, a frontend for three kinds of users, testing that proves correctness, and deployment with CI and
Docker. More importantly, it shows how I think: I care that numbers are right, that limits are stated honestly,
and that the tool actually helps the person using it.
