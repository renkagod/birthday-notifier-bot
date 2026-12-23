import asyncio
import os
from datetime import datetime
from types import SimpleNamespace

import pytest
from bot import screens
from bot.database import add_birthday, find_birthday_id, get_note, remember_message, set_note
from bot.notes import append_items, item_key, note_items, remove_item

os.environ.setdefault("BOT_TOKEN", "1:TEST")

USER = 5


def test_items_drop_bullets_and_blank_lines():
    assert note_items("- Книга\n\n • носки \n+ чай\n-5 кг") == ["Книга", "носки", "чай", "-5 кг"]
    assert note_items(None) == []


def test_append_keeps_old_items():
    assert append_items(None, "Книга") == "Книга"
    assert append_items("Книга", "- носки\n- чай") == "Книга\nноски\nчай"


def test_remove_takes_only_one_item():
    assert remove_item("Книга\nноски\nчай", item_key("носки")) == ("Книга\nчай", "носки")
    assert remove_item("чай\nчай", item_key("чай")) == ("чай", "чай")
    assert remove_item("Книга", item_key("носки")) is None


def test_note_prompt_lists_items_with_remove_buttons():
    text = screens.render_note_prompt(7, "Маша", "Книга\n1. носки")
    assert f'data="note_rm:7:{item_key("Книга")}"' in text
    assert r"- 1\. носки" in text
    assert 'data="note_done:7"' in text


def test_note_prompt_caps_buttons():
    text = screens.render_note_prompt(7, "Маша", "\n".join(f"n{i}" for i in range(45)))
    assert text.count("note_rm:") == 40
    assert "И ещё 5." in text


@pytest.fixture
def chat(temp_db, monkeypatch):
    """Feeds updates through the real dispatcher; every rich message the bot shows is recorded."""
    from aiogram.types import Chat, Message, Update, User
    from bot import main

    shown = []
    date = datetime(2026, 1, 1)
    tg_chat = Chat(id=USER, type="private")
    user = User(id=USER, is_bot=False, first_name="U")

    async def call(_bot, method, timeout=None):
        rich = getattr(method, "rich_message", None)
        if rich is None:
            return True
        shown.append(rich.markdown)
        message_id = getattr(method, "message_id", None) or 1000 + len(shown)
        return Message(message_id=message_id, date=date, chat=tg_chat)

    monkeypatch.setattr(type(main.bot.session), "__call__", lambda self, *a, **kw: call(*a, **kw))

    def feed(**update):
        async def run():
            await main.dp.feed_update(main.bot, Update.model_validate({"update_id": 1, **update}))
        asyncio.run(run())
        return shown[-1]

    def message(message_id, **extra):
        return {"message_id": message_id, "date": date, "chat": tg_chat, "from": user, **extra}

    def say(text, reply_to=None):
        extra = {"reply_to_message": message(reply_to)} if reply_to else {}
        return feed(message=message(1, text=text, **extra))

    def press(data):
        return feed(callback_query={"id": "1", "from": user, "chat_instance": "1", "data": data,
                                    "message": message(500, text="x")})

    yield SimpleNamespace(say=say, press=press)
    main.edited.clear()


def test_flow_append_remove_and_undo(chat):
    b_id = add_birthday(USER, "Маша", "03.08.1990", None, "Книга")

    chat.press(f"note:{b_id}")
    assert "Дописал" in chat.say("носки\nчай")
    assert get_note(b_id) == "Книга\nноски\nчай"

    remove = f"note_rm:{b_id}:{item_key('носки')}"
    assert "Убрал: носки" in chat.press(remove)
    assert get_note(b_id) == "Книга\nчай"
    assert "уже нет" in chat.press(remove)
    assert get_note(b_id) == "Книга\nчай"

    chat.say("шарф")  # the list is still open after a removal
    assert get_note(b_id) == "Книга\nчай\nшарф"
    chat.press(f"revert:{b_id}")
    assert get_note(b_id) == "Книга\nчай"


def test_flow_reply_with_plus_appends(chat):
    b_id = add_birthday(USER, "Маша", "03.08.1990", None, "Книга")
    remember_message(USER, 77, "person", b_id)
    chat.say("+ носки", reply_to=77)
    chat.say("заметка: чай", reply_to=77)
    assert get_note(b_id) == "Книга\nноски\nчай"
    assert find_birthday_id(USER, "Маша") == b_id


def test_flow_overflow_keeps_the_note(chat):
    b_id = add_birthday(USER, "Маша", "03.08.1990", None)
    set_note(b_id, "x" * 990)
    chat.press(f"note:{b_id}")
    assert "Не помещается" in chat.say("y" * 20)
    assert get_note(b_id) == "x" * 990


def test_flow_foreign_note_is_not_touched(chat):
    b_id = add_birthday(USER + 1, "Маша", "03.08.1990", None, "Книга")
    chat.press(f"note_rm:{b_id}:{item_key('Книга')}")
    assert get_note(b_id) == "Книга"
