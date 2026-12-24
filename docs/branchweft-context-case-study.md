# What made Branchweft's context grow by 97,821 tokens?

A review feature added a generated HTML demo to Branchweft. The page embeds examples for visitors, but the maintained source template is a different file.

[PR #38](https://github.com/metraflaxtech-png/branchweft/pull/38) increased estimated repository context from 86,769 to 184,590 tokens. The new generated page, `docs/review.html`, accounts for 85,020 of those 97,821 added tokens. The maintained template is `src/branchweft/review.html`.

| Measurement | Estimated tokens |
|---|---:|
| Before the PR | 86,769 |
| After the PR | 184,590 |
| Change | +97,821 |
| Generated page | +85,020 |
| Post-PR scan excluding only the generated page | 99,570 |

## Reproduce it

In a fresh temporary working directory, with Git and Python available:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install repoweight==0.3.0
git clone https://github.com/metraflaxtech-png/branchweft.git
cd branchweft
git checkout bf5173cf7be4be19ad92badfde68e60afe24fda7
repoweight diff 3ff986edea1d95dfdcd36e62a6495ed6a85dafdb HEAD --json --html ../context-diff.html > ../diff.json
repoweight scan . --json > ../full.json
repoweight scan . --exclude 'docs/review.html' --json > ../scoped.json
git status --short
```

The scans differ by exactly one file and 85,020 estimated tokens (46.06% of the unfiltered snapshot). The maintained template is still present, at 4,818 estimated tokens. The generated page stays tracked and published, and the working tree remains clean. The exclusion is an input to the scan, not a Git ignore or deletion.

This does not mean a model was charged 85,020 fewer tokens. In fact, a 32k pack already skipped the generated page: both filtered and unfiltered packs selected the same 14 paths, including the maintained template. The default 100k pack also selected the same 24 paths. The benefit here is understanding repository context weight and keeping the scope explicit.

## Put that in a PR workflow

The source directory `src/branchweft` grew from 19,749 to 26,965 estimated tokens (+7,216). Try a deliberately scoped policy in the same checkout:

```sh
printf '%s\n' '{"version":1,"rules":[{"path":"src/branchweft","max_growth":8000}]}' > ../budget.json
repoweight diff 3ff986edea1d95dfdcd36e62a6495ed6a85dafdb HEAD --budget-file ../budget.json --json --html ../budget.html > ../budget-result.json
```

An 8,000-token growth threshold passes for this PR (exit 0); change the limit to 5,000 and rerun to observe a violation (exit 1) with JSON and HTML evidence still written. This is an illustrative policy, not a recommendation that every repository use the same cap. In CI, keep the policy on the trusted base branch rather than letting a PR change the budget it is evaluated against.

[Try a small PR budget demo](https://metraflaxtech-png.github.io/repoweight/examples/pr-context-budget.html). This report uses a two-file fixture; the commands above reproduce the Branchweft PR. The estimator is approximate and does not measure model token consumption.
