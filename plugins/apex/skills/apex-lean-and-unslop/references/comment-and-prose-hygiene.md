# `comment-sicko` Workaround Rules & `unslop` Prose Checklist

## 1. Auditing Justification Comments & Lint Suppressions

When you encounter `// IMPORTANT: do not touch`, `# Workaround for...`, `@ts-expect-error`, or `# type: ignore`:
1. **Trace & `/apex:why` First**: Check git blame/commits before deleting an `IMPORTANT` note.
2. **External Constraint -> Keep & Cite**: If caused by an upstream bug or RFC outside this repo, keep a tight 1-line comment naming the upstream version/issue.
3. **Internal Surprise -> `MUST KILL` Reshape**: If the comment warns about a footgun in **our own code** (hidden mutation, order-dependent init, misleading function name), mark the symbol `MUST KILL`, fix the root design/type so the footgun cannot happen, and delete the comment!

---

## 2. `unslop` Prose Rules (Commits, Docs, Specs & Chat)

1. **Ban AI Vocabulary**: Cut *delve, crucial, pivotal, landscape, testament, underscore, foster, vibrant, tapestry, showcase, leverage, utilize* (say *use*).
2. **Say `is` / `has`**: Replace *"serves as"*, *"stands as"*, *"boasts"*, *"features"*.
3. **Cut Trailing `-ing` Fluff**: Delete empty participles (*"...ensuring seamless scalability"*, *"...highlighting the importance of..."*).
4. **Ban Abstract Buzzwords**: Replace *substrate, flywheel, paradigm, nexus, north star, surface, scaffolding* with the literal file, function, queue, or table.
5. **No Performative Openers or Closers**: Never open with *"You're absolutely right!"*, *"Great catch!"*, or close with *"I hope this helps! Let me know if..."*. Lead directly with the fact, fix, or decision.
6. **Sentence Case Headings & Concrete Numbers**: Say *"Cut p95 query latency from 420ms to 38ms"*, never *"Significantly enhanced performance"*.
