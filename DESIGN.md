# Design

## The idea: trust is size

In Swiss design, size shows what matters most. Here the network decides what matters, so size is the data.

- **Names.** Each agent's name is as big as its score. When Mallory cheats, her name shrinks on screen.
- **The record.** The whole history is one disc, after Josef Müller-Brockmann's concert posters of thick arcs. Each ring is an agent, each arc is a job, and the needle is the latest event. A ring gets thicker as its agent earns trust. A thin line across the rings shows who hired whom.
- **Going back.** The end of the needle is a handle. Drag it and the names, rings and story return to that moment. This also shows how the system works: scores are never stored, so any past score can be worked out again.
- **The label.** The centre of the disc counts the events in TRACE, the shared memory, and opens the history.
- **Stop.** Stopping the network turns the whole page red, so nobody can miss it.

The rest is quiet so these can be loud. The look follows Swiss design (the International Typographic Style), and things are grouped by Gestalt principles. Below are the habits that make a site look AI-generated, how our first version measured up, and the rules we follow.

## What makes a site look AI-generated

One sign proves nothing. Several together suggest nobody made a decision.

| Area | Signs reported | Sources |
|---|---|---|
| Colour | Purple-blue gradients, gradient text, glows, neon on dark, cream with terracotta, grey text on a coloured background | 1, 2, 3 |
| Type | One fashionable font for everything, oversized headline, italic serif headline, sizes too close together, tiny labels | 1, 3 |
| Labels | Small capitals above headings, badge above the headline, 01 / 02 / 03 on things that aren't steps | 1, 3 |
| Shapes | Everything rounded, cards inside cards, identical card grids, coloured stripe on one side, soft wide shadows, glass panels | 1, 3 |
| Layout | Everything centred, the same spacing everywhere, a giant number with a small label | 1 |
| Motion | Pulsing dots, bouncing, marquees, sections fading in | 1, 3 |
| Icons | Emoji or an icon tile above every heading | 1, 2, 3 |
| Words | Slogans that fit any product, invented numbers, "not X, but Y", too many dashes | 1, 3 |

An automated check of 1,590 projects launched on Hacker News found four or more such patterns on 22% of them (reported in 3).

## What was wrong with our first version

| Problem | Fix |
|---|---|
| Extra-wide, extra-bold display font used for everything | Helvetica in two weights |
| Headings, labels and text all close in size | Clear jumps between sizes, and the biggest type is always the data |
| Large cobalt panel with pale blue-grey text on it | Black and white |
| Four accent colours: blue, yellow, green, red | One: red, only for failing, cheating and stopping |
| Rounded boxes, pill switch, outlined buttons | Square corners, no outlines, no shadows |
| Tilted yellow cards, circles and moving stripes on the chart | One shape: an arc per job, running from hired to judged |
| Similar gaps everywhere, thin lines between everything | Space does the grouping |
| Check history sat beside Stop everything, though unrelated | Each control sits with the thing it affects |
| The goal was cut off in its box | The goal is shown in full |

## One thing at a time

The version before this one put everything on the first screen: the names, the record, a key, a job form, four attacks and the controls. That was 20 things to click, above nearly five screens of jobs, history and definitions. Each part was readable, but a visitor couldn't tell what mattered.

- **One page for each question, one disc.** Home, Agents, History, Safety and Help each do one job. The disc stays in place on the first three, so moving between them never feels like leaving.
- **Home is one sentence.** It says what is happening now, or what this is when nothing is. Under it are at most two actions, chosen for that moment: make a worksheet, open it, send in a cheat, let the agents work again.
- **Choices appear when they are needed.** The four attacks are behind **Send in a cheat**, each with a line saying what it does. Stopping one agent is on that agent's page.
- **Jobs and history are one list.** Each job is a line that opens. Only the newest starts open.
- **Space separates things.** There are no lines or boxes to do it, so the gaps are large, and largest between things that aren't related.

## Showing why

- **Reasons are one click away, never on the first screen.** An agent's page says why its trust is what it is. Each change opens to what happened, the rule and the sum.
- **One bar for every comparison.** Trust, and points when hiring, are the same black bar out of 100. A mark shows the lowest score that can be hired.
- **The page follows the needle.** An open explanation changes as the record turns, so it is always about the moment on screen.
- **A second view for conversations.** The record shows time. "Who talked to whom" shows one message at a time, always passing through the network, in place of the record and never beside it.
- **Presenting is separate from controlling.** The grey bar only changes what is shown. The red button is the only thing that stops the agents.

## Two readers

A teacher and an engineer should both understand the same screen.

- **Say what to look at.** A first visit offers a six-step guide. It uses what really happened on this network, not a mock-up.
- **Plain words first.** The network writes exact records, such as "Best match is Author (score 71, profile match 31%)". The page says "Author was the best choice to write the questions, with a trust score of 71". `web/words.js` holds this wording, and a test fails if a new kind of record has none.
- **Technical details second.** The exact record, calculation and signature are one click away on every detail page.
- **Always say what is happening.** While agents work, the headline reports each step. Playing back the past stops on each event that matters, for long enough to read it.
- **Every name has a job title and a score**, so nobody has to guess who Planner is.

## Rules

1. **Hierarchy.** One headline and the record come first, then one line of explanation, then the actions. **Stop everything** is in the same corner on every page.
2. **Type.** Helvetica in two weights. Headlines are about three times the size of the text under them. Text is 17 pixels, and nothing people need to read is below 14.
3. **Alignment.** Text starts at the left with an uneven right edge. Only the label at the centre of the disc is centred.
4. **Proximity.** Each control sits with what it affects: stopping an agent on its page, Check for changes on the history it checks.
5. **Similarity.** A black box is the suggested next step, and a grey one is the alternative. Red stops everything. Underlined text opens something.
6. **Common region.** Only buttons and the disc have a background. Nothing else is boxed.
7. **Colour.** Red always means failed, cheated or stopped, and words say so too.
8. **Motion.** Things move only when the data does: names change size and the needle turns. Playing the history only starts when someone asks. People who ask for reduced motion get none.
9. **Focus.** Point at a name and the other rings fade. Details open over the words, so the record stays in view.

## Sources

1. [Impeccable's slop catalogue](https://impeccable.style/slop/)
2. [7 signs a UI has been vibe coded](https://www.thefountaininstitute.com/blog/signs-vibe-coded-ui), The Fountain Institute
3. [Eight signs your website looks AI-generated](https://keyfusion.com.tr/en/blog/does-your-website-look-ai-generated), Key Fusion
4. [15 signs a website was built with AI](https://mattcullerton.com/tokdocs/15-signs-a-website-was-built-with-ai-from-impeccable-s-slop-catalog/), Matt Cullerton, who warns that swapping one trend for the next fixes nothing
5. [International Typographic Style](https://opentextbc.ca/graphicdesign/chapter/1-6-its/), Graphic Design and Print Production Fundamentals
6. [Proximity principle in visual design](https://www.nngroup.com/articles/gestalt-proximity/), Nielsen Norman Group
