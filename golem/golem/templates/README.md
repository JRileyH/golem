# golem's templates

The web app's HTML lives here, as Jinja templates rendered with autoescape on (render.py). Python
decides what a page shows; its template says how it looks.

## The rules

1. **One template per page module**, named after it (`insightspage.py` → `insightspage.html`): a file
   of macros, one for each function that draws HTML, with the function's name. The Python function
   keeps its name and arguments, works out what to show, and calls its macro:

   ```python
   T = macros("insightspage.html")

   def headline(r: Report, days: int | None, now: datetime) -> Markup:
       ...  # the numbers, the words
       return T.headline(nums, line, delta, sizes, aside)
   ```

   A private function's macro drops the underscore (`_hidden` calls `T.hidden`): Jinja doesn't
   export macros whose names start with one.

   `page.html` is the frame around every page; `pages.html` holds the pieces everything shares
   (setting rows, forms, badges, a job's route, a step's sheet).

2. **Everything is escaped unless it's already HTML.** A macro's result is `Markup` (HTML); anything
   else put into a template is escaped. So pass text as text (`str`), never escaped by hand, and pass
   HTML from another function as the `Markup` it returns. No `html.escape`, no `|safe`, no f-strings
   or `+` building HTML in Python. `Markup("...")` only around a fixed string of golem's own (an
   icon's SVG), and `Markup("{} ago.").format(text)` for a few words around a value (it escapes the
   value). Join Markup with `Markup().join(parts)` or `Markup(", ").join(parts)`.

   Beware `Markup + str`: the str is escaped. That's right for text, wrong for an HTML string, which
   is why no HTML may be a plain string.

3. **Attributes.** A value put into an attribute is quoted, with single quotes:
   `href='{{ url }}'`, `aria-label='{{ name }}'`. A number may go unquoted (`value={{ job.id }}`), and
   a fixed word stays as it is (`class=hint`). JSON for a script in an attribute: `{{ value|tojson }}`
   inside single quotes (`onsubmit='return confirm({{ message|tojson }})'`).

4. **Line breaks vanish.** A line break in a template's text, and the indentation after it, are left
   out of its HTML (render.Spaceless), so lay templates out to read. To keep a space at the end of a
   line, end the line with one (better: keep the sentence on one line). Inside `{{ }}`, `{% %}` and
   `{# #}` nothing changes. So a script or a stylesheet never goes in a template, where joining its
   lines would break it (a `//` comment swallows the rest): it goes in `golem/golem/static/` and into
   the page with `static(name)`; values it needs go in as data, with `|tojson`.

5. **Entities** are markupsafe's: `'` → `&#39;`, `"` → `&#34;`, as tests expect.

6. **Copy** speaks as a tool (docs/ux decision U45): what a thing is or what to do, never how it
   works inside. `just copy` writes every page's words to copy.md to read through.

7. **Text helpers stay text.** A function that gives words (`span`, a status line) returns `str`; one
   that gives HTML (a `<time>`, a link) returns `Markup`. Don't mix: a status line with a `<time>` in it
   is Markup, built with `Markup("{}, starting {}").format(...)`.
