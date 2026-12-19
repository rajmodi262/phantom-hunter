# Phantom Hunter

**Every data centre announced is a promise. This tells you which ones are real.**

![The tracker replayed from 2019 to today](docs/screenshots/time-machine.gif)

[Open the demo](https://rajmodi262.github.io/phantom-hunter/), no sign-in needed.

Companies announce far more data centres than they build. Sales and investment teams lose months on projects that exist only in a press release. Phantom Hunter reads the news on 398 projects in India, Malaysia, Singapore and Indonesia. It keeps only what it can prove from the article.

## What it found

| | |
|---|---|
| Announced | 57.1 GW |
| Likely, after scoring | 21.2 GW |
| Has power already secured | 12% of announced capacity |
| Planted errors caught by the checker | 98.5% of 5,301 |

## The honest part

We replayed the past and compared the score with what happened.

- Once building has started, the score is reliable.
- **Before that, it is no better than a coin flip** (AUC 0.56, range 0.40 to 0.70).

News does not hold that signal. Official filings might, and they are the next step.

## How it works

A language model proposes facts. Code checks each one: is the quote in the article, and is it about this project? If not, the fact is dropped. Every score can be opened to see its parts.

![Overview page](docs/screenshots/01-overview.png)

## Run it

```bash
git clone https://github.com/rajmodi262/phantom-hunter.git
cd phantom-hunter
cp .env.example .env
docker build -t phantom-hunter .
docker run --env-file .env -p 8000:8000 phantom-hunter
```

On Windows, `Start_PhantomHunter.bat` starts it without Docker. The project has 191 server tests and 20 for the page.

## Limits

- It uses public news only. It can name a power supplier for just 14 projects.
- 57% of the projects rest on a single source.
- The labels for one audit were made by AI and wait for a human check.

All tests, numbers and setup notes are in the [full report](docs/FULL_REPORT.md). Built by a team of four. Licence: [MIT](LICENSE)
