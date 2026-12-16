# golem Settings (General, Modes, Kits, Tags, Agents)

golem as a whole, in five **Settings tabs** (U40), each lighting the Main nav's **Settings**:

| Tab | Route | Code |
| --- | --- | --- |
| **General** | `/settings` · no Back link · regions: work, golem | `web.settings_page` → `home.general`, `home.github_card`, `home.images_card` |
| **Modes** | `/settings/modes` · no Back link | `web.modes_page` → `home.modes_tab` |
| **Kits** | `/settings/kits` · no Back link | `web.kits_page` → `kitspage.tab` ([kits.md](kits.md)) |
| **Tags** | `/settings/tags` · no Back link | `web.tags_page` → `home.tags_card` |
| **Agents** | `/settings/agents` · no Back link · region: keys | `web.agents_page`, `web.make_agent_key` → `home.agents_tab`, `home.agent_keys` |

A mode's own page is [mode.md](mode.md). Built 2026-11-29 (U20, U21, U40, U42); the GitHub and Images cards 2026-12-05; the Password card 2026-12-06; Agents 2026-12-16.

## Today: General

```
┌─ Top bar:                         Settings ──────────────┐
├─ Settings tabs:  [General]   Modes   Tags ───────────────┤
│ ┌ This device ─────────────────────────────────────────┐ │ 1
│ │ Signed in                            [Sign out]      │ │
│ │ Notifications       Off              [Turn on]       │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Password ────────────────────────────────────────────┐ │ 2
│ │ Password  Changing it signs out every other device.  │ │
│ │ [Current] [New] [New again]      [Change password]   │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ GitHub ──────────────────────────────────────────────┐ │ 3  one of four states, below
│ │ GitHub App   Not connected…         [Connect GitHub] │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Images ──────────────────────────────────────────────┐ │ 4
│ │ Images kept per project              [3 ▾]           │ │
│ │ Disk they use      About 1.2 GB: 7 images of 3 projects │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Work ────────────────────────────────────────────────┐ │ 5  the Banner's "Settings" link lands here
│ │ All work            Running          [Pause all]     │ │
│ │ Parallel workers                     [1 ▾]           │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ golem ───────────────────────────────────────────────┐ │ 6
│ │ Version   abc1234 on stable, up to date [Check now]  │ │
│ │ Upgrade                              [Upgrade now]   │ │  only when behind
│ │ Upgrade automatically                [Off]           │ │
│ │ ▾ What's new: the new commits                        │ │  only when behind
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

Signed out, the sign-in card replaces all six groups.

The **Password** card changes the password golem's sign-in takes (`web.change_password`, at least
12 characters, the current one first). Every other device is signed out; this one stays signed in.
A forgotten one: a new `GOLEM_WEB_PASSWORD` on the box replaces it, as the sign-in card says.

The **GitHub** card is the box's GitHub App (`github.py`): the App golem works on GitHub as, made
from here rather than as tokens by hand. It isn't a region: a refresh never swaps its form.

```
Not connected                                          Made, not installed
┌ GitHub ─────────────────────────────────────────┐    ┌ GitHub ─────────────────────────────────────────┐
│ GitHub App                     [Connect GitHub] │    │ GitHub App                        On GitHub ↗   │
│ Not connected. Nothing can be built or shipped… │    │ golem-box-dev: made, not installed on org yet.  │
│                                                 │    │ Install        [Install on org] [Check again]   │
└─────────────────────────────────────────────────┘    │ Choose All repositories…                        │
                                                       │ Disconnect                       [Disconnect]   │
Connected (and "To fix" only when it lacks something)  │                                                 │
┌ GitHub ─────────────────────────────────────────┐    └─────────────────────────────────────────────────┘
│ GitHub App                        On GitHub ↗   │
│ golem-box-dev: connected, and installed on org. │    Off (no deployer), or the deployer can't be asked
│ To fix                           [Check again]  │    ┌ GitHub ─────────────────────────────────────────┐
│ It lacks workflows: approve its permissions…    │    │ GitHub App                                      │
│ Disconnect                       [Disconnect]   │    │ Off: this golem runs without GitHub.            │
│                                                 │    └─────────────────────────────────────────────────┘
└─────────────────────────────────────────────────┘
```

Connecting is three taps, two of them on GitHub: **Connect GitHub** here (posts the App's manifest to
GitHub's new-App page for the org) → Create GitHub App there → GitHub returns to `/github/created`,
which hands the code to the deployer and goes on to GitHub's install page → Install there → GitHub
returns to `/github/installed`, which comes back to this card with a Toast. While nothing is
connected and golem has no token variable either, Now's news says so.

The **Images** card is about the projects' own images on this box: each is built by the project's
CI on GitHub and fetched when it deploys, and the deployer keeps those of a project's latest
releases. The number is the deployer's, set from here (only golem can: no worker). Like the GitHub
card it isn't a region, so a refresh never swaps its select; it asks the deployer when the page is
opened. When the deployer can't be asked, or there is none, its one row says so.

## Today: Modes

```
├─ Settings tabs:   General  [Modes]   Tags ───────────────┤
│ ┌ Modes ───────────────────────────────────────────────┐ │
│ │ Requests run in              [Claude power ▾]        │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Claude power  [default]                            › │ │
│ │ Claude Code · How golem has always worked…           │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ OpenCode free                                      › │ │
│ │ OpenCode · OpenCode Zen's free models…               │ │
│ └──────────────────────────────────────────────────────┘ │
```

## Today: Tags

```
├─ Settings tabs:   General   Modes  [Tags] ───────────────┤
│ ┌ Tags ────────────────────────────────────────────────┐ │
│ │ ▬ Game   2 projects  [amethyst ▾] [Rename…] [Delete] │ │
│ │ ▬ Other  1 project   [slate ▾]    [Rename…] [Delete] │ │
│ │ [A new tag, like Dev Tool]                [Add tag]  │ │
│ └──────────────────────────────────────────────────────┘ │
```

## Today: Agents

```
├─ Settings tabs:   General   Modes   Kits   Tags  [Agents] ┤
│ ┌ The Laptop key ──────────────────────────────────────┐ │  only on the page that made it: not a region,
│ │ Copy it now: it isn't shown again.                   │ │  so a refresh never takes it away
│ │ [Copy the key] [Copy the command]                    │ │
│ │ golem_…                                              │ │
│ │ To use golem from Claude Code, run this where you…   │ │
│ │ claude mcp add --transport http golem …/mcp --header…│ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Agent keys ──────────────────────────────────────────┐ │  region: keys
│ │ Your own agent sessions … golem's MCP server is at … │ │
│ │ Laptop  …x1Yz · Used 3 minutes ago [Read, and ask with my OK ▾] [Delete] │
│ │ [Where it's used, like Laptop] [Read, and ask… ▾] [Make a key] │
│ │ Read only: … With your OK: … Steer: …                │ │
│ └──────────────────────────────────────────────────────┘ │
```

Keys for the Architect's own agent sessions to use golem through its MCP server at `/mcp` (`agents.py`,
`mcp.py`). Each is shown once, on the page that made it (the POST is answered with the page, not
redirected, so the key is never in an address), and golem keeps only its hash. What it may do is its
level, changed from its select at any time:

- **Read only**: everything, as the web app shows it signed in.
- **Read, and ask with my OK** (the default): its asks are jobs held under Needs you on Now, as an Ask
  card (Start it, Turn it down, or Send something to add, which starts it too), pushed to the
  Architect's devices. No agent can OK one.
- **Read, ask and steer**: its asks start at once, and it can reply to a job, approve a check-in or a
  pick, move or stop a job, and pause or resume a project.

## Elements

| Tab | Group / row | Controls | Action |
| --- | --- | --- | --- |
| General | **This device** → Signed in | Sign out | `POST /logout` |
| General | **This device** → Notifications | Turn on, Send a test, Turn off; the row's hint says whether it's on (plus an iPhone tip). Not a region, so a refresh never swaps its buttons | `/push/…` from the page's script (pwa.CLIENT) |
| General | **GitHub** → GitHub App | Not connected: Connect GitHub (a form posted to github.com, with a `state` only a signed-in page here can make). Connected: the App's name, and a link to it on GitHub | a post to GitHub; back at `/github/created` |
| General | **GitHub** → Install | Only while the App isn't installed on the org: Install on <org> (a link to GitHub), Check again | a link; `github-check` |
| General | **GitHub** → To fix | Only while an installed App lacks something (a permission, all repositories, or it's suspended): what to do on GitHub, and Check again | `github-check` |
| General | **GitHub** → Disconnect | Disconnect (asks first): the deployer forgets the App's key; the Toast says where to delete the App on GitHub | `github-disconnect` |
| General | **Images** → Images kept per project | 1…20 (3 to start): how many of each project's latest releases have their images kept on the box, the live one included. Saves on change; older images go at each project's next deploy | `images-keep` |
| General | **Images** → Disk they use | About how much disk the projects' images take, and how many there are | none |
| General | **Work** → All work | Pause all / Resume all | `pause-all`/`resume-all` |
| General | **Work** → Parallel workers | 1…MAX; the hint warns when memory is tight (under about 2 GB each), and says how many processes golem's memory cap has killed since it started (when any); either way, with the box's total, to raise GOLEM_MEM_LIMIT | `workers` |
| General | **golem** → Version | Check now; the hint says what's running, on which channel (stable, edge, or a golem dev's main: the checkout's branch), and how far behind | `check-version` |
| General | **golem** → Upgrade | Upgrade now (asks first; only when behind and allowed), or why not / what's happening | `upgrade` |
| General | **golem** → Upgrade automatically | On/Off; "What's new" folds the new commits | `auto-upgrade` |
| Modes | **Modes** → Requests run in | golem's default mode (signed in) | `default-mode` |
| Modes | **Modes** → the list | one row per mode: its name (→ its Mode page), Default, its harness and what it's for | links |
| Tags | **Tags** | per tag: colour, rename, Delete; Add tag (signed in) | `tag-add`/`-rename`/`-color`/`-delete` |
| Agents | **Agent keys** | per key: what it may do (saves on change), Delete (asks first); Make a key with a name and what it may do | `agent-key-level`, `agent-key-delete`; `POST /settings/agents` |

## How you get here

The Main nav (General), the Settings tabs, the Banner (to General → Work), the New project
redirect when signed out, "The tags ›" in Project settings (to Tags), and GitHub's two returns
(`/github/created`, `/github/installed`, to General → GitHub).
