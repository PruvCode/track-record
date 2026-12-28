# Design

## The idea: trust is size

In Swiss design, size shows what matters most. Here the network decides what matters, so size is the data.

- **Names.** Each agent's name is as big as its score. When Mallory cheats, her name shrinks on screen.
- **The record.** The whole history is one disc, after Josef Müller-Brockmann's concert posters of thick arcs. Each ring is an agent, each arc is a job, and the needle is the latest event. A ring gets thicker as its agent earns trust. A thin line across the rings shows who hired whom.
- **Going back.** The end of the needle is a handle. Drag it and the names, rings and story return to that moment. This also shows how the system works: scores are never stored, so any past score can be worked out again.
- **The label.** The centre of the disc is TRACE, the shared memory, with its record count and the button that checks it.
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

## Two readers

A teacher and an engineer should both understand the same screen.

- **Say what to look at.** The first visit starts a six-step guide. It shows one thing at a time and fades the rest, and it uses what really happened on this network, not a mock-up.
- **Plain words first.** The network writes exact records, such as "Best match is Author (score 71, profile match 31%)". The page says "Author was the best choice to write the questions, with a trust score of 71". `web/words.js` holds this wording, and a test fails if a new kind of record has none.
- **Technical details second.** The exact record, calculation and signature are one click away on every detail page.
- **Always say what is happening.** While agents work, the headline reports each step. When they finish, it says so and offers the worksheet.
- **Every name has a job title and a score**, so nobody has to guess who Planner is.

## Rules

1. **Hierarchy.** Names and the record come first. The controls come next, in one black bar. Tasks and history sit below.
2. **Type.** Helvetica in two weights. Text is 15 pixels, or 22 when it matters more, such as a verdict in the history. Finished steps of a task are set large and fill in as the work moves on.
3. **Alignment.** Text starts at the left with an uneven right edge. Only the label at the centre of the disc is centred.
4. **Proximity.** Each control sits with what it affects: Stop beside each name, Check for changes on the record it checks.
5. **Similarity.** A solid box does something. Red stops everything. Underlined text opens something.
6. **Common region.** Only the control bar and the disc have a background. Nothing else is boxed.
7. **Colour.** Red always means failed, cheated or stopped, and words say so too.
8. **Motion.** Things move only when the data does: names change size and the needle turns. Playing the history only starts when someone asks. People who ask for reduced motion get none.
9. **Focus.** Point at a name and the other rings fade. Details open over the names, so the record stays in view.

## Sources

1. [Impeccable's slop catalogue](https://impeccable.style/slop/)
2. [7 signs a UI has been vibe coded](https://www.thefountaininstitute.com/blog/signs-vibe-coded-ui), The Fountain Institute
3. [Eight signs your website looks AI-generated](https://keyfusion.com.tr/en/blog/does-your-website-look-ai-generated), Key Fusion
4. [15 signs a website was built with AI](https://mattcullerton.com/tokdocs/15-signs-a-website-was-built-with-ai-from-impeccable-s-slop-catalog/), Matt Cullerton, who warns that swapping one trend for the next fixes nothing
5. [International Typographic Style](https://opentextbc.ca/graphicdesign/chapter/1-6-its/), Graphic Design and Print Production Fundamentals
6. [Proximity principle in visual design](https://www.nngroup.com/articles/gestalt-proximity/), Nielsen Norman Group
