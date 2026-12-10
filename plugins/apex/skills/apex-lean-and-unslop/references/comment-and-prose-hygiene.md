# `comment-sicko` Rules, `unslop` Checklist & Technical Writing Structure

## 1. Auditing Justification Comments & Lint Suppressions

When you encounter `// IMPORTANT: do not touch`, `# Workaround for...`, `@ts-expect-error`, or `# type: ignore`:
1. **Trace & `/apex:why` First**: Check git blame/commits before deleting an `IMPORTANT` note.
2. **External Constraint -> Keep & Cite**: If caused by an upstream bug or RFC outside this repo, keep a tight 1-line comment naming the upstream version/issue.
3. **Internal Surprise -> `MUST KILL` Reshape**: If the comment warns about a footgun in **our own code** (hidden mutation, order-dependent init, misleading function name), mark the symbol `MUST KILL`, fix the root design/type so the footgun cannot happen, and delete the comment.

---

## 2. `unslop` Prose Rules (Commits, Docs, Specs & Chat)

1. **Ban AI Vocabulary**: Cut *delve, crucial, pivotal, landscape, testament, underscore, foster, vibrant, tapestry, showcase, leverage, utilize* (say *use*).
2. **Say `is` / `has`**: Replace *"serves as"*, *"stands as"*, *"boasts"*, *"features"*.
3. **Cut Trailing `-ing` Fluff**: Delete empty participles (*"...ensuring seamless scalability"*, *"...highlighting the importance of..."*).
4. **Ban Abstract Buzzwords**: Replace *substrate, flywheel, paradigm, nexus, north star, scaffolding* with the literal file, function, queue, or table.
5. **Open With the Substance**: The first sentence is the fact, fix, or decision. When you offer options, end with your recommendation. Skip praise of the question, agreement phrases, and sign-off lines.
6. **Sentence Case Headings & Concrete Numbers**: Say *"Cut p95 query latency from 420ms to 38ms"*, never *"Significantly enhanced performance"*.

---

## 3. Technical Writing Structure (`technical-writing`)

Apply these rules whenever authoring or editing READMEs, docs, RFCs, commit messages, or PR descriptions:
1. **One Document, One Diataxis Mode** (split and link instead of mixing modes):
   - *Tutorial* (learning by doing): State what the reader builds; every step produces a visible output.
   - *How-To* (steps to solve a problem): Assume competence; imperative action steps only.
   - *Reference* (dry lookup): Describe exact flags, types, paths, and defaults; zero opinion.
   - *Explanation* (why & trade-offs): Design context, constraints, and rejected alternatives.
2. **Google Developer Style**:
   - Address the reader as *"you"* in the present tense; put the condition **before** the instruction (*"To skip hooks in this repo, run..."*, not *"Run... if you want to skip hooks"*).
   - Never write *"simply"*, *"easily"*, or *"just"* in procedural steps.
   - Write real symbol, file, flag, and command names in backticks; verify every count or tree listing against the repo at commit time.
3. **One Thought Per Sentence (STE / Global English)**:
   - Split instructions longer than ~20 words and explanatory sentences longer than ~25 words.
   - Make every *"it"*, *"this"*, and *"they"* point to a single unambiguous noun (never use bare *"this"* to point at an entire preceding paragraph).
   - Use periods, colons, or parentheses instead of semicolons or em dashes.
