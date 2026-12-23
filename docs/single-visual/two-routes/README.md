# Two ways from Shanghai to Rotterdam: handoff pack

Avoiding the Suez Canal takes a ship all the way around Africa, 3,200 nautical miles further.

The article was written as a sample. Its figures are real, and their sources are in examples/README.md.

## What is here

- `index.html`: The working scroll page. Keep the refs folder beside it.
- `passage.md`: The whole article, proposed and original, with a reason for each change.
- `data.csv`: Every figure, with its source and where it is shown.
- `pack.pdf`: Everything on paper: steps, phone, notes, and the text in full at the end.
- `step-N.svg` and `step-N-phone.svg`: each step as an editable drawing, with a named group for each part.

## Notes for the desk

| Part | Must stay | Open to the desk |
| --- | --- | --- |
| A. Routes | Both start and end together, so only the middle differs. The Suez route stays on screen when the Cape route arrives. | The exact course of each line. These were drawn by hand to follow the sea. |
| B. Rulers | Both are drawn to one scale and start at the same edge. They carry the true distances, which a flat map distorts. | Whether they sit under the map or beside it. |
| C. Map | It keeps its place and size from step to step. | The projection, and how much detail the coast has. |
| D. Place names | Only the places the sentence needs at that step. | Type and position. |
| E. Colour | The Cape route is the only thing in colour. | Which colour. |

## Phone

The map stays at the top of the screen with both rulers under it. All of Africa stays in view. Place names keep a readable size.

## Questions for the writer

- **Do ships in this example call anywhere?.** The figures are for a trip without stops. The next paragraph says port calls make the gap wider. Should the map say so too?
- **Which Cape route?.** The article does not say how close to land ships pass or whether they refuel on the way. The line is a sketch.

## References

- Step 1: one example ship, with both ends of its trip named. [CSIS ChinaPower Project, “Crossroads of Commerce: How the Taiwan Strait Propels the Global Economy”](https://features.csis.org/chinapower/china-taiwan-strait-trade/)
- Step 2: one route to a step, on a map that never moves. [CSIS ChinaPower Project, “Crossroads of Commerce: How the Taiwan Strait Propels the Global Economy”](https://features.csis.org/chinapower/china-taiwan-strait-trade/)
- Step 3: the old route stays on screen, and the longest is saved for last. [CSIS ChinaPower Project, “Crossroads of Commerce: How the Taiwan Strait Propels the Global Economy”](https://features.csis.org/chinapower/china-taiwan-strait-trade/)
- Step 4: everything returns to full strength for the comparison. [The Straits Times, “Is your bus really late, or does it just feel like it? Inside Singapore’s bus network”](https://www.straitstimes.com/multimedia/graphics/2026/07/singapore-bus-waits/index.html)

Made from `description.json` by `python3 -m single_visual`. Change that file, not these.
