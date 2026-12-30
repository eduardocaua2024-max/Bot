import os
import json
import asyncio
from datetime import datetime

import discord
from discord.ext import tasks, commands
import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
API_KEY = os.getenv("CURSEFORGE_API_KEY")
CHANNEL_ID = int(os.getenv("CHANNEL_ID"))

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

SEEN_FILE = "seen.json"
seen_ids = set()

# Categorias do Minecraft no CurseForge
CATEGORIES = {
    4471: "Modpack",
    6: "Mod",
    # Adicione outros classId se quiser (ex: resource packs, shaders etc.)
}

def load_seen():
    global seen_ids
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            seen_ids = set(json.load(f))

def save_seen():
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen_ids), f)

def get_category_name(class_id):
    return CATEGORIES.get(class_id, "Addon")

async def check_new_content():
    try:
        headers = {
            "x-api-key": API_KEY,
            "Accept": "application/json"
        }

        all_candidates = []

        # Busca em cada categoria
        for class_id, category_name in CATEGORIES.items():
            params = {
                "gameId": 432,
                "classId": class_id,
                "sortField": 11,      # ReleasedDate
                "sortOrder": "desc",
                "pageSize": 30
            }
            response = requests.get(
                "https://api.curseforge.com/v1/mods/search",
                headers=headers,
                params=params,
                timeout=15
            )
            response.raise_for_status()
            data = response.json()
            items = data.get("data", [])

            for item in items:
                if item.get("id") not in seen_ids:
                    item["_category"] = category_name
                    all_candidates.append(item)

        if not all_candidates:
            print("Nenhum conteúdo novo.")
            return

        # Ordena por data de lançamento (mais recente primeiro)
        all_candidates.sort(
            key=lambda x: x.get("dateReleased") or "",
            reverse=True
        )

        # Pega só o mais recente
        item = all_candidates[0]
        item_id = item.get("id")
        seen_ids.add(item_id)

        category = item.get("_category", "Addon")

        channel = bot.get_channel(CHANNEL_ID)
        if not channel:
            print("Canal não encontrado!")
            return

        embed = discord.Embed(
            title=item.get("name", "Sem nome"),
            url=item.get("links", {}).get("websiteUrl") or f"https://www.curseforge.com/minecraft/{category.lower()}s/{item.get('slug')}",
            description=item.get("summary") or "Sem descrição disponível.",
            color=0xF16436,
            timestamp=datetime.utcnow()
        )
        logo = item.get("logo", {}).get("thumbnailUrl")
        if logo:
            embed.set_thumbnail(url=logo)

        embed.add_field(name="Categoria", value=category, inline=True)
        embed.add_field(
            name="Downloads",
            value=f"{item.get('downloadCount', 0):,}",
            inline=True
        )
        date_released = item.get("dateReleased")
        if date_released:
            embed.add_field(
                name="Lançado em",
                value=date_released[:10],
                inline=True
            )
        embed.set_footer(text=f"CurseForge • Novo {category}")

        await channel.send(embed=embed)
        save_seen()
        print(f"Notificado: [{category}] {item.get('name')}")

    except Exception as e:
        print(f"Erro na checagem: {e}")

@tasks.loop(minutes=1)
async def periodic_check():
    await check_new_content()

@bot.event
async def on_ready():
    print(f"Bot online como {bot.user}")
    load_seen()
    if not periodic_check.is_running():
        periodic_check.start()
    await check_new_content()

@bot.command()
async def check(ctx):
    await ctx.send("Fazendo checagem manual...")
    await check_new_content()
    await ctx.send("Checagem concluída!")

bot.run(TOKEN)