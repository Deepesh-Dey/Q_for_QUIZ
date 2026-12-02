# Fraction Check: Adaptive Diagnostic Quiz

A five-question quiz on fractions that looks for the reason behind a wrong answer, not only whether it was wrong. Each wrong option is linked to a named misconception. When a student misses a question, the app explains that specific mistake and asks a similar question. At the end, it lists the misconceptions the student is likely to have.

**Demo video:** [Watch the screen recording](https://drive.google.com/file/d/1fJHgXQnUZdJvuOf2p0B4fXf3eDtLreqU/view?usp=sharing)

| Question with explanation | Final report |
|---|---|
| ![A follow-up question with the explanation above it](docs/followup.png) | ![The report listing likely and recovered misconceptions](docs/report.png) |

## Features

- Five questions on comparing, adding and finding fractions, each with a follow-up question
- A separate, short explanation for every wrong option
- Every answer saved in a SQLite database
- A final report that labels each misconception as **likely**, **possible** or **recovered**, with a practice tip and the questions where it appeared
- Time taken, average time per question and follow-ups answered correctly
- A review of all answers with the time for each, and a print-friendly report
- English and Tamil (தமிழ்), switchable at any point without losing progress
- Light and dark themes
- Resumes where the student stopped if the page is reloaded; restarting the server begins a new quiz
- Works on phones and with the keyboard (keys 1, 2, 3 and Enter)
- Fractions shown with the numerator above the denominator

## Tools used

| Part | Choice |
|---|---|
| Server | Python with Flask |
| Database | SQLite, using Python's built-in `sqlite3` module |
| Web page | HTML, CSS and JavaScript, with no framework and no build step |
| Tests | pytest |

## Setup

You need Python 3.10 or newer.

```bash
git clone https://github.com/Deepesh-Dey/Q_for_QUIZ.git
cd Q_for_QUIZ
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**macOS or Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open <http://127.0.0.1:5000> in a browser. Press `Ctrl+C` in the terminal to stop the server. The database file `quiz.db` is created automatically.

If port 5000 is already in use, set the `PORT` environment variable to another number before starting.

### View the saved answers

This prints the most recent quiz attempt from the database:

```powershell
.\.venv\Scripts\python.exe view_db.py
```

On macOS or Linux, use `.venv/bin/python view_db.py`.

### Run the tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

On macOS or Linux, use `.venv/bin/python -m pytest`.

The tests check the question content, the full quiz from start to finish, the follow-up path, rejection of invalid or repeated answers, what is saved in the database, and how the report classifies misconceptions.

## How the quiz works

1. The student answers a main question.
2. If the answer is correct, a one-line note confirms why, and the quiz moves on.
3. If it is wrong, the app explains the mistake behind the chosen option, then asks a follow-up on the same idea with new numbers. The correct answer to the first question is not shown yet.
4. If the follow-up is also wrong, the app shows the correct answer and explains again.

The report then classifies each misconception:

| Result | Rule |
|---|---|
| Likely misconception | Seen two or more times |
| Possible misconception | Seen once, and the student did not correct it on a follow-up |
| Recovered after the explanation | Seen once, and the follow-up was answered correctly |

The score counts only the five main questions answered correctly on the first try.

### Time taken

Each question is timed from when it appears until the student checks the answer. Time spent on the feedback after answering is not counted. The total adds up all questions, including follow-ups, and the average is per question answered. There is no time limit.

## Misconceptions

| ID | The student thinks or does this | Tested in |
|---|---|---|
| `BIGGER_DENOMINATOR` | A bigger denominator means a bigger fraction | Q1, Q5 |
| `SAME_NUMERATOR_EQUAL` | Fractions with the same numerator are equal | Q1 |
| `ADD_ACROSS` | Adds numerators together and denominators together | Q2 |
| `MULTIPLY_INSTEAD_OF_ADD` | Multiplies when asked to add | Q2 |
| `ADD_SAME_TO_BOTH` | Adding the same number to top and bottom keeps the value | Q3 |
| `CHANGE_ONE_PART` | Changes only the top or only the bottom | Q3 |
| `DIVIDE_BY_NUMERATOR` | Divides by the numerator when finding a fraction of a number | Q4 |
| `FORGET_TO_MULTIPLY` | Finds one part but does not multiply by the numerator | Q4 |
| `CANT_COMPARE_DIFFERENT_DENOMINATORS` | Fractions with different denominators cannot be compared | Q5 |

## Project structure

```
app.py            Web server and API
quiz.py           Quiz rules: next question, feedback and report
db.py             Database tables and queries
questions.json    All questions, explanations and misconceptions, in both languages
view_db.py        Prints saved answers
static/           The web page: index.html, style.css, app.js, strings.js
tests/            Automated tests
```

## API

| Method and path | Purpose | Errors |
|---|---|---|
| `POST /api/sessions` | Start a quiz and get the first question. Body: `{"lang": "en"}` | 400 unsupported language |
| `GET /api/sessions/<id>/next` | Get the current question or follow-up, or `"done": true` | 404 unknown session |
| `POST /api/sessions/<id>/answers` | Save an answer and get feedback. Body: `{"question_id", "option_id", "lang", "time_ms"}` (`time_ms` is optional) | 400 invalid input, 404 unknown session, 409 repeated or out-of-order answer |
| `GET /api/sessions/<id>/summary` | Get the score, misconceptions and answer review | 404 unknown session, 409 quiz not finished |

## Database

**sessions**: `id`, `lang`, `started_at`, `completed_at`

**answers**: `id`, `session_id`, `question_id`, `is_followup`, `option_id`, `is_correct`, `misconception_id`, `lang`, `answered_at`, `time_ms`

Each question can be answered only once per session. Times are stored in UTC.

## Design choices

**Each wrong option has its own misconception.** A score shows how many answers were wrong. Linking options to misconceptions shows why, so the explanation can address the actual mistake. For the same reason, `BIGGER_DENOMINATOR` is tested in two questions: seeing it in different places is stronger evidence.

**A follow-up separates a slip from a real gap.** One wrong answer could be a misread or a guess. Asking about the same idea again gives a second piece of evidence.

**The quiz position comes from the saved answers.** The server does not keep a separate "current question" value. It reads the saved answers and works out what comes next. This means there is only one record to keep correct, and reloading the page continues from the right place. This applies while the server is running. After a restart, the app opens at the start page, and earlier answers remain in the database.

**The server checks every answer.** The browser never receives which option is correct along with a question. The server also rejects repeated or out-of-order answers.

**Time is recorded, not limited.** A countdown can push students to rush or guess, and a wrong answer would then say less about their understanding. Time is shown only in the final report.

**Questions are kept in a data file.** A teacher or content writer can correct wording or a translation in `questions.json` without changing program code. The tests catch missing translations or unmapped options.

**Both languages are sent together.** The browser already has the English and Tamil text, so switching is instant and does not affect the quiz. The language and theme are remembered in the browser.

**Plain tools.** The quiz has a few screens, so HTML, CSS and JavaScript are enough. This keeps setup to one install command and makes the code easy to read.

## Current limitations

- The Tamil text has not yet been reviewed by a Tamil speaker.
- With three options and one follow-up, a student can sometimes guess correctly. The report is a hint for a teacher, not a final judgement.
- The browser measures time, so it should be treated as a guide. Reloading the page restarts the timer for that question, time away from the screen is included, and one question is capped at one hour.
- There are no user accounts. A quiz attempt is remembered only in the browser that started it, and cannot be continued after the server restarts.
- The built-in Flask server is meant for local use. A public deployment would need a production server.

## What I would build next

1. More topics, such as decimals and ratios, each with its own question file
2. A larger question bank, with the next question chosen from the student's past mistakes
3. A teacher view showing common misconceptions across a class
4. Student sign-in and a history of progress
5. PostgreSQL or Supabase for use by many students at once
6. AI-suggested follow-up questions, checked by a teacher before students see them
