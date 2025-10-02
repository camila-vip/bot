from dotenv import load_dotenv
from telethon import TelegramClient, events
import os
import asyncio
import json

# Estado de ejecución
is_spamming = False
FAILED_GROUPS_FILE = 'failed_groups.json'

def load_failed_groups():
    if os.path.exists(FAILED_GROUPS_FILE):
        with open(FAILED_GROUPS_FILE, 'r') as f:
            return set(json.load(f))
    return set()

def save_failed_group(group_id):
    failed = load_failed_groups()
    failed.add(group_id)
    with open(FAILED_GROUPS_FILE, 'w') as f:
        json.dump(list(failed), f)

async def getListOfGroups(client, excluded_ids, excluded_names):
    try:
        dialogs = await client.get_dialogs()
        failed_groups = load_failed_groups()
        groups_info = []
        for dialog in dialogs:
            if dialog.is_group or dialog.is_channel:
                if dialog.id in excluded_ids or dialog.title in excluded_names or dialog.id in failed_groups:
                    continue
                entity = await client.get_entity(dialog.id)
                can_send = entity.default_banned_rights is None or not entity.default_banned_rights.send_messages
                if can_send:
                    groups_info.append({'group_id': dialog.id, 'group_name': dialog.title})
        return groups_info
    except Exception as e:
        print(f"Error al obtener grupos: {e}")
        return []

async def getMessagesFromGroup(client, group_id):
    try:
        messages = []
        async for msg in client.iter_messages(group_id, limit=1):
            messages.append(msg)
        return messages
    except Exception as e:
        print(f"Error obteniendo mensajes: {e}")
        return []

async def spam_loop(client, spammer_groups, logs_channel, excluded_ids, excluded_names):
    global is_spamming
    while True:
        if not is_spamming:
            await asyncio.sleep(5)
            continue

        try:
            groups_info = await getListOfGroups(client, excluded_ids, excluded_names)
            if not groups_info:
                await client.send_message(logs_channel, "⚠️ No hay grupos disponibles para enviar.")
                await asyncio.sleep(60)
                continue

            all_messages = []
            for group_id in spammer_groups:
                messages = await getMessagesFromGroup(client, group_id)
                if messages:
                    all_messages.append(messages[0])

            await client.send_message(logs_channel, f'<b>📝 Total de anuncios cargados:</b> <code>{len(all_messages)}</code>', parse_mode="HTML")

            for idx, msg in enumerate(all_messages):
                await client.send_message(logs_channel, f'<b>🚀 Enviando anuncio {idx + 1}/{len(all_messages)}</b>', parse_mode="HTML")
                for group in groups_info:
                    try:
                        if msg.forward:
                            await client.forward_messages(group["group_id"], msg.id, msg.chat_id)
                        else:
                            if msg.media:
                                await client.send_file(group["group_id"], msg.media, caption=msg.text or "")
                            else:
                                await client.send_message(group["group_id"], msg.text or "")
                        await asyncio.sleep(60)
                    except Exception as e:
                        save_failed_group(group["group_id"])
                        await client.send_message(logs_channel, f"<b>❌ Error en grupo {group['group_name']}:</b>\n<code>{str(e)}</code>", parse_mode="HTML")

                await client.send_message(logs_channel, f'✅ Anuncio {idx + 1} enviado a {len(groups_info)} grupos.\n⏳ Esperando 5 minutos...', parse_mode="HTML")
                await asyncio.sleep(300)

            await client.send_message(logs_channel, "<b>🏁 Todos los anuncios fueron enviados correctamente.</b>\n⏳ Descansando 5 minutos antes de reiniciar...", parse_mode="HTML")
            await asyncio.sleep(300)

        except Exception as e:
            await client.send_message(logs_channel, f"<b>❗ Error general:</b>\n<code>{str(e)}</code>", parse_mode="HTML")
            await asyncio.sleep(60)

async def main():
    load_dotenv()
    api_id = int(os.getenv("API_ID"))
    api_hash = os.getenv("API_HASH")
    phone = os.getenv("PHONENUMBER")
    logs_channel = os.getenv("LOGS_CHANNEL")
    spammer_groups = [int(x.strip()) for x in os.getenv("SPAMMER_GROUPS", "").split(",") if x.strip()]
    excluded_groups = [int(x.strip()) for x in os.getenv("EXCLUDED_GROUPS", "").split(",") if x.strip()]
    excluded_group_names = [x.strip() for x in os.getenv("EXCLUDED_GROUP_NAMES", "").split(",") if x.strip()]

    client = TelegramClient("bot_spammer", api_id, api_hash)
    await client.start(phone=phone)

    @client.on(events.NewMessage(pattern='/start'))
    async def start_handler(event):
        global is_spamming
        is_spamming = True
        await event.respond("✅ Spam iniciado.")

    @client.on(events.NewMessage(pattern='/stop'))
    async def stop_handler(event):
        global is_spamming
        is_spamming = False
        await event.respond("🛑 Spam detenido.")

    await client.send_message(logs_channel, "🤖 Bot encendido. Usa /start para comenzar y /stop para detener.", parse_mode="HTML")

    asyncio.create_task(spam_loop(client, spammer_groups, logs_channel, excluded_groups, excluded_group_names))
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())
