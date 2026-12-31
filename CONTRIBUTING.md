# Submitting a pack

1. Fork this repository and put your pack's folder in `packs/<your pack id>/` (the folder with `pack.json`, not the built file).
2. Run `python3 -m crowpack check packs/<your pack id>`. It must report no errors.
3. Open a pull request. Say what the pack is for and confirm that you made everything in it.

A check runs on every pull request and shows the previews. A person at Crow Tech then tries the pack on a real canvas. Accepted packs appear in CrowDraw and on crow.sg with your name.

## What we accept

- Your own work, or work you have the right to give away under the licence you name. No tracings, no exports from other apps' or artists' brush sets, no logos, characters or photographs of people who haven't agreed.
- Licences: `CC0-1.0`, `CC-BY-4.0` or `CrowDraw-Pack-1.0`. Licences that forbid commercial use or changes don't work for art tools, so we can't take those.
- Brushes that each do a distinct job. Twelve good ones beat sixty similar ones.
- Content fit for all ages.
- An id that starts with a publisher name you'll keep using. `crowdraw.` is reserved for Crow Tech.

Submit the whole pack. If it has more than one kind of item, we publish each kind on its own as well, so people can get only your brushes, for example.

## Updating

Raise `version` in `pack.json` and open another pull request. Keep the ids of the pack and its items: people's favourites and edits depend on them.

## Something wrong with a pack?

[Open an issue](../../issues/new/choose) with the pack's name, or write to the address on https://crow.sg/apps/crowdraw/support/. If a pack uses your work without permission, tell us which item and where the original is. We take it out of the library while we look into it.
