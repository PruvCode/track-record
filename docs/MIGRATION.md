# Moving an older network to this version

Nothing has to be converted. An older `data/` folder opens as it is, and shows the same scores, because the original rules are still the default and no saved record changed.

| New | What it means for an older network |
|---|---|
| Rules by version | `original` stays in force. The other ways of counting are worked out from the same records |
| `owner-evidence`, `careful-ranking`, `newcomer-turns`, `reconcile` | Off until a person switches them on. The switch is a signed record, so earlier decisions keep the rules of their time |
| `retire` | A new signed command that takes a lesson out of use. The lesson stays in the history |
| Message numbers start with `n` | TRACE took a rare all-digit number for a bank card, and the message was refused. Older messages stay valid |
| Search records | The same as before under the original rules. Under other rules they also name the rules and the evidence used |

**Going back.** A network that never used a new experiment or `retire` also opens in the older version. One that did needs this version, because the older one doesn't know those records.

**Trying the new rules on an old network** changes nothing: `uv run trackrecord compare FOLDER` shows what each version would have chosen.
