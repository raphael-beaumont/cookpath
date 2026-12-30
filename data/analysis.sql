-- Separate local generation from deterministic paths to avoid masking inference cost.
SELECT run, mode, COUNT(*) AS cases, SUM(passed) AS passed,
       ROUND(median(elapsed_ms), 2) AS median_ms
FROM observations
GROUP BY run, mode ORDER BY run, mode;

-- Check for regressions under the same labelled expectation.
SELECT c.id, c.recipe, c.prompt, c.expected, b.actual AS baseline, a.actual AS model_run
FROM cases c
JOIN observations b ON c.id=b.case_id AND b.run='baseline'
JOIN observations a ON c.id=a.case_id AND a.run='evaluation'
WHERE b.passed=1 AND a.passed=0 ORDER BY c.id;

-- Inspect intention coverage. These are synthetic examples, not real user frequencies.
SELECT expected, COUNT(*) AS dialogues, COUNT(DISTINCT recipe) AS recipes
FROM cases GROUP BY expected ORDER BY dialogues DESC;
