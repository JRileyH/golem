from app.web import templates


def draw(call: str) -> str:
    use = '{% from "ui/{{name.snake}}.html" import {{name.snake}} %}'
    return templates.env.from_string(use + "{{ " + call + " }}").render()


def test_draws_it() -> None:
    # KIT-TODO: what it draws for what it's given.
    assert '<span class="{{name}}"' in draw('{{name.snake}}("Hello")')
    assert "Hello" in draw('{{name.snake}}("Hello")')
