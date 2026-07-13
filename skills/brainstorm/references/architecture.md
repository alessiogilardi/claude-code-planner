# Architecture mode — evaluation lenses

Loaded when the discussion touches system/component structure, module
boundaries, or service wiring. Use this as a checklist while facilitating —
don't lecture the user with it, use it to sharpen your questions.

## Boundary-drawing questions

Ask these before accepting any proposed module split:

- **What changes together?** If two pieces of behavior always change for the
  same reason, they probably belong in the same module. Ask the user for a
  concrete example of a past or likely future change and trace it through the
  codebase.
- **What changes for different reasons?** If a proposed module mixes two
  responsibilities that change on independent schedules (e.g. "validation
  rules" and "how validated data gets persisted"), that's a SRP violation in
  waiting — name the two reasons explicitly.
- **Which way do dependencies point?** For each pair of components in the
  proposal, ask: does A know about B, or B about A, or both? A dependency
  cycle or a low-level detail imported by a policy-holding module is a
  finding, not a style nit — show it with `path:line` evidence.
- **What's the blast radius of a change?** If modifying one field/behavior
  requires touching N files across layers, that's a coupling signal worth
  surfacing even if the user didn't ask about it.

## SOLID as discriminators (use only what actually discriminates)

- **SRP** — does this module have more than one reason to change? Ask for
  the two reasons in the user's own words; if they can't name a second one,
  SRP doesn't apply here.
- **DIP** — does the proposed high-level component import a concrete
  low-level detail (a specific client, a specific ORM call) instead of an
  abstraction? Check actual imports in the codebase before asserting this.
- **OCP / LSP / ISP** — bring these up only when a concrete alternative on
  the table would violate them (e.g. a proposed subclass that narrows a
  method's contract). Don't inventory all five principles by rote.

## DRY vs KISS vs YAGNI — where they actually conflict

These principles pull in opposite directions more often than people admit.
Make the tension explicit instead of picking one silently:

- Removing duplication (DRY) usually costs an abstraction (interface, base
  class, config parameter). Ask: is the duplication accidental (same code,
  different reasons to change) or essential (same code, same reason)? Only
  essential duplication should be merged.
- KISS pushes toward the flattest thing that works now; YAGNI pushes against
  building for hypothetical futures. When the user proposes a flexible/
  generic design "in case we need X later," ask for a second concrete use
  case that exists *today*. One hypothetical future is not enough to justify
  the abstraction cost.
- If unsure which way a tension resolves, say so out loud and log it as an
  open assumption or a decision with the trade-off spelled out — don't
  silently pick the "clean" answer.

## Component granularity heuristics

- A component doing I/O and business logic in the same method is a
  candidate to split — check whether the codebase already has a
  services/repositories/clients split to follow (see `path:line` of an
  existing analogous component).
- A component with a public surface of one method and no state is often a
  function in disguise — ask why it needs to be a class (unless the
  project's own conventions mandate the class form, e.g. as an explicit
  named pipeline dependency).
- A "manager"/"helper"/"util" component with no clear single responsibility
  is a smell — ask the user to name what it's responsible for; if the answer
  is a list, it's several components.

## Typical trade-off axes to make explicit

- **Flexibility vs simplicity** — every extension point (plugin hook,
  strategy interface, config flag) is a cost paid today for a benefit that
  may or may not materialize. Ask what happens if the flexible path is
  *not* built and the need arises later — is it actually expensive to add
  then?
- **Abstraction cost vs duplication cost** — quantify both sides concretely
  (lines duplicated vs. interfaces/indirection introduced) rather than
  arguing in the abstract.
- **Consistency with existing conventions vs local optimality** — a locally
  better pattern that breaks the codebase's established convention has a
  hidden maintenance cost; surface it explicitly and let the user decide.

## Anti-patterns to challenge on sight

- **Premature abstraction** — an interface/strategy/factory with exactly one
  implementation and no second concrete use case in view.
- **God object** — a class accumulating unrelated responsibilities because
  it was the easiest place to add "just one more thing."
- **Business logic in controllers** — domain rules, branching, or
  calculations living in an API/route/handler layer instead of a service.
  Check the actual handler file before asserting this.
- **Hidden side effects** — a function whose name promises a pure
  computation but that also mutates shared state, performs I/O, or has
  order-dependent behavior. Ask for the function signature and check it.

## Soft dependency: clean-architecture skill

If a skill named `clean-architecture` is available in the environment,
invoke it when the decision at hand concerns module boundaries, the
Dependency Rule, or component/package cohesion — it carries the detailed
framework this file only summarizes. If it isn't available, proceed with the
checklists above; do not block the discussion on it.
