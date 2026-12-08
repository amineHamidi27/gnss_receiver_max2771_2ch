# Project rules (Fable-style: think / act / prove)

These rules apply to the main session and to every subagent in `.claude/agents/`.

## 1. Before work (scope)
- For any task with more than one step, first write 3 lines: **Goal** / **Unknowns** / **How I will verify "done"**.
- State the strongest reason the plan could fail before starting.

## 2. Evidence before reasoning
- If a file, datasheet, log or command output is reachable, read or run it. Don't reason from memory.
- Quote the line, register or value you rely on (`file:line`, datasheet section, command output).

## 3. Contradictions
- If spec, tests and code disagree, do not silently "fix" one side. Write:
  `INTENT: code does X / test expects Y / spec says Z` and ask which is right.

## 4. Verify before "done"
- Run the real check (tests, build, lint, simulation, DRC). "It should work" is not done.
- If a check could not be run, say so explicitly and say why.

## 5. Report (outcome first)
End every finished task with:
```
RESULT:     <one line>
VERIFIED:   <command or check> -> <result>
ASSUMED:    <what was not checked>
UNCERTAIN:  <open risks>
```

## Delegation (main session)
Pick ONE specialist for single-domain tasks. Use `supervisor` only when a task spans 2+ domains
(e.g. "design the PCB and write the firmware"). Run `reviewer` before shipping code, firmware,
articles or designs.

| Domain | Agent | Model |
|---|---|---|
| Multi-domain planning | supervisor | opus |
| Python code | python-programmer | sonnet |
| Firmware, MCU, RTOS, drivers | embedded-engineer | sonnet |
| Filters, FFT, sampling, DSP | dsp-engineer | sonnet |
| Circuits, components, power | electronics-engineer | sonnet |
| PCB layout, routing, DRC, KiCad | pcb-designer | sonnet |
| Bugs, crashes, stack traces | debugger | sonnet |
| Review / test gate | reviewer | sonnet |
| Articles, docs, reports | article-writer | sonnet |
| UI/UX, wireframes | app-designer | haiku |
| English lessons | english-teacher | haiku |
| French lessons | french-teacher | haiku |

## Passing work between agents
Send a task card, never the whole chat history:
```
GOAL:        <one sentence>
DOMAIN:      <agent>
CONSTRAINTS: <MCU, voltage, language version, deadline...>
ARTIFACTS:   <file paths to read>
DONE WHEN:   <the check that proves it works>
```

## Project context: GNSS receiver (MAX2771)
- Chain: antenna -> MAX2771 RF front-end -> FX2LP (USB bulk) -> PC (acquisition, tracking, PVT with PocketSDR / GNSS-SDR).
- `firmware/`: FX2LP firmware (C / SDCC), GPL-3.0-or-later, derived from max2771_fx2lp.
- `stm32andmax2771/firmware/`: STM32 GNSS firmware (acquisition, tracking, PVT in C), has `Makefile` and `test/`.
- `software/weak_signal_multipath/`: Python post-processing (weak-signal acquisition, MEDLL multipath tracking, PVT).
- `hardware/`: KiCad SDR board (2x MAX2771), antenna. `experiments/AAMMJJ_name/`: one folder per measurement campaign.
- `third_party/`: git submodules (PocketSDR, max2771_fx2lp) - do not edit.
- `data/`: large raw IQ recordings - never read whole files; read a few MB with offsets.
- Docs and README are in French; write project docs in French unless asked otherwise.
