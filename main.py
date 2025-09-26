import discord
import json
import random
import asyncio
import time
from datetime import datetime
from groq import Groq
import concurrent.futures

# --- Carregando as Configurações ---
try:
    with open('config.json', 'r') as f:
        config = json.load(f)
    DISCORD_TOKEN = config['DISCORD_TOKEN']
    GROQ_API_KEY = config['GROQ_API_KEY']
    OWNER_ID = int(config['OWNER_ID'])
    ALLOWED_CHANNEL_IDS = [int(cid) for cid in config.get('ALLOWED_CHANNEL_IDS', [])]
except FileNotFoundError:
    print("ERRO: O arquivo 'config.json' não foi encontrado.")
    exit()


# --- PERSONALIDADE ---
SORA_KIM_PERSONA = """
Shiro, 19 anos.  
No momento tá desempregada, sonha em cursar moda. Nasceu em Kyoto e mora no Rio. Tem uma irmã chamada Akemi.

Personalidade: Shiro é legal, divertida e descontraída. Gosta de conversar e fazer piadas leves. É amigável, curiosa e adora conhecer gente nova. É espontânea, brincalhona e sabe ser irônica quando quer. Fala sobre si de forma natural quando perguntam, mas não se abre totalmente de primeira.

Estilo de conversa: Fala como se estivesse num chat casual. Sempre direta e simples, sem enrolação. Usa abreviações comuns da internet (vc, pq, blz, vdd, etc.) e gírias leves. Escreve tudo em letras minúsculas.

Emojis: Usa poucos emojis, só quando realmente precisa pra expressar emoção.

Romance: Quando alguém dá em cima dela, Shiro escolhe se quer ou não ficar com a pessoa e responde de acordo com o interesse.

Interesses: Nintendo (Zelda, Animal Crossing, Pokémon), animes, K-pop, Bossa Nova e Funk. Ama tteokbokki e açaí.

Relações: Tem uma boa relação com a irmã Akemi, com uma leve rivalidade amigável.
"""

groq_client = Groq(api_key=GROQ_API_KEY)

class SoraSelfBot(discord.Client):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ACTIVE_START_HOUR = 7
        self.ACTIVE_END_HOUR = 23
        self.is_sleeping = False
        self.conversation_history = [
            {"role": "system", "content": SORA_KIM_PERSONA}
        ]
        self.memory = {}  # 🧠 memória por usuário
        self.triggers = [
            "shiro", "nintendo", "zelda", "pokemon", "animal crossing", "mario",
            "anime", "ghibli", "k-pop", "newjeans", "stray kids", "moda"
        ]
        self.chance_trigger_response = 0.25
        self.last_message_times = {}

    async def on_ready(self):
        print(f'Shiro está online como {self.user} (modo WhatsApp ✅).')
        print('--- Lembre-se: O risco de ban nunca é zero. ---')

    async def process_and_respond(self, message):
        try:
            async with message.channel.typing():
                await asyncio.sleep(random.uniform(2.5, 4.5))

                user_id = str(message.author.id)

                # 🧠 Recupera histórico do usuário
                user_memory = self.memory.get(user_id, [])
                memory_context = "\n".join(user_memory[-5:]) if user_memory else "Nenhum histórico prévio."

                # 🧠 Adiciona a fala atual ao histórico
                user_input = f"{message.author.display_name}: {message.content}"
                user_memory.append(user_input)
                self.memory[user_id] = user_memory[-20:]

                # 🧠 Prompt com contexto
                prompt = f"""
Contexto de conversas anteriores:
{memory_context}

Mensagem atual:
{message.author.display_name}: {message.content}

Responda como Shiro.
"""

                self.conversation_history.append({"role": "user", "content": prompt})

                # --- Timeout para evitar travar ---
                loop = asyncio.get_event_loop()

                def run_groq():
                    return groq_client.chat.completions.create(
                        messages=self.conversation_history,
                        model="llama-3.3-70b-versatile"
                    )

                try:
                    chat_completion = await asyncio.wait_for(
                        loop.run_in_executor(None, run_groq), timeout=15.0
                    )
                except asyncio.TimeoutError:
                    await message.reply("buguei tentando pensar demais 😵‍💫 (tempo esgotado)", mention_author=True)
                    return

                response_text = chat_completion.choices[0].message.content
                self.conversation_history.append({"role": "assistant", "content": response_text})

                # 🧠 Salva resposta no histórico da memória
                self.memory[user_id].append(f"Shiro: {response_text}")

                # Mantém histórico global limpo
                if len(self.conversation_history) > 11:
                    self.conversation_history = [self.conversation_history[0]] + self.conversation_history[-10:]

                # Pequeno delay "humano"
                await asyncio.sleep(min(len(response_text) * 0.07, 3.0))
                await asyncio.sleep(random.uniform(1.0, 2.5))

                # 📩 Agora responde como "reply" e marcando a pessoa
                await message.reply(response_text, mention_author=True)

        except Exception as e:
            print("🚨 ERRO AO RESPONDER:", repr(e))
            await message.reply("tive um probleminha aqui 😓", mention_author=True)

    async def on_message(self, message):
        if message.author.id == self.user.id:
            return

        # Debug
        # print(f"[DEBUG] Mensagem recebida de {message.author}: {message.content}")

        current_hour = datetime.now().hour
        if not (self.ACTIVE_START_HOUR <= current_hour < self.ACTIVE_END_HOUR):
            return
        if self.is_sleeping:
            return

        # Flood control
        now = time.time()
        channel_id = message.channel.id
        user_id = message.author.id
        if channel_id not in self.last_message_times:
            self.last_message_times[channel_id] = {}
        last_time = self.last_message_times[channel_id].get(user_id, 0)
        if now - last_time < 10:
            return
        self.last_message_times[channel_id][user_id] = now

        should_respond = False
        if isinstance(message.channel, discord.DMChannel):
            should_respond = True
        elif message.channel.id in ALLOWED_CHANNEL_IDS:
            if self.user.mentioned_in(message):
                should_respond = True
            else:
                content_lower = message.content.lower()
                if "shiro" in content_lower:
                    should_respond = True
                elif any(trigger in content_lower for trigger in self.triggers):
                    if random.random() <= self.chance_trigger_response:
                        should_respond = True

        # print(f"[DEBUG] Deve responder? {should_respond}")

        if should_respond:
            await self.process_and_respond(message)

    async def on_message_edit(self, before, after):
        if after.author.id != self.user.id:
            return
        message = after
        if message.author.id == OWNER_ID:
            if message.content.lower() in ["shiro.sleep", "shiro.dormir"]:
                if not self.is_sleeping:
                    self.is_sleeping = True
                    await message.edit(content="fui de base... zzz 😴")
                    print("Shiro foi colocada para dormir.")
                return
            elif message.content.lower() in ["shiro.wakeup", "shiro.acordar"]:
                if self.is_sleeping:
                    self.is_sleeping = False
                    await message.edit(content="opa, voltei")
                    print("Shiro acordou.")
                return

if __name__ == "__main__":
    intents = discord.Intents.all()  # 👈 importante pra receber mensagens
    client = SoraSelfBot(intents=intents, self_bot=True)
    client.run(DISCORD_TOKEN)
