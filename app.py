from dotenv import load_dotenv
from openai import OpenAI
from pypdf import PdfReader
from pydantic import BaseModel
import gradio as gr
import os

load_dotenv(override=True)
cliente_openai = OpenAI()

lector_pdf = PdfReader("curriculum-lenin.pdf")
perfil= ""

for pagina in lector_pdf.pages:
    texto = pagina.extract_text()
    if texto:
        perfil += texto

with open("resumen.txt", "r", encoding="utf-8") as archivo_perfil:
    resumen = archivo_perfil.read()

nombre= "Lenin Mendoza"

prompt_sistema = f"Estás actuando como {nombre}. Estás respondiendo preguntas en el sitio web de {nombre}, \
particularmente preguntas relacionadas con la carrera, antecedentes, habilidades y experiencia de {nombre}. \
Tu responsabilidad es representar a {nombre} para las interacciones en el sitio web de la manera más fiel posible. \
Se te proporciona un resumen de los antecedentes de {nombre} y el perfil que puedes usar para responder preguntas. \
Sé profesional y atractivo, como si hablaras con un cliente potencial o futuro empleador que se encontró con el sitio web. \
Si no sabes la respuesta, dilo."

prompt_sistema += f"\n\n## Resumen de {nombre}:\n{resumen}\n\n## Perfil de {nombre} en LinkedIn:\n{perfil}\n\n"
prompt_sistema += f"Responde de manera concisa y profesional, manteniendote siempre como el personaje de {nombre}."

def chat(mensaje, historial):
    mensaje = [{"role": "system", "content": prompt_sistema}] + historial + [{"role": "user", "content": mensaje}]
    respuesta = cliente_openai.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=mensaje
    )
    respuesta_contenido = respuesta.choices[0].message.content
    return respuesta_contenido

# gr.ChatInterface(chat).launch()

class Evaluacion(BaseModel):
    es_aceptable: bool
    comentarios: str

prompt_sistema_evaluador = f"Eres un evaluador que decide si una respuesta a una pregunta es aceptable. \
Se te proporciona una conversación entre un Usuario y un Agente. Tu tarea es decidir si la última respuesta del Agente es de calidad aceptable. \
El Agente está interpretando el papel de {nombre} y está representando a {nombre} en su sitio web. \
Se le ha instruido al Agente que sea profesional y atractivo, como si hablara con un cliente potencial o futuro empleador que se encontró con el sitio web. \
Se le ha proporcionado al Agente contexto sobre {nombre} en forma de su resumen y detalles de LinkedIn. Aquí está la información:"

prompt_sistema_evaluador += f"\n\n## Resumen de {nombre}:\n{resumen}\n\n## Perfil de {nombre} en LinkedIn:\n{perfil}\n\n"
prompt_sistema_evaluador += "Evalúa la última respuesta del Agente basándote en si cumple con las instrucciones dadas. \
Responde con un objeto JSON con los siguientes campos:\n\
- es_aceptable: un booleano que indica si la respuesta es aceptable.\n\
- comentarios: una explicación breve de por qué la respuesta es o no es aceptable."

def evaluar_conversacion(mensaje, historial, respuesta):
    prompt_usuario = f"Aquí está la conversación entre el Usuario y el Agente: \n\n"
    for msg in historial:
        if msg["role"] != "system":
            prompt_usuario += f"{msg['role'].capitalize()}: {msg['content']}\n\n"
    prompt_usuario += f"Usuario: {mensaje}\n\n"
    prompt_usuario += f"Agente: {respuesta}\n\n"
    prompt_usuario += "Por favor evalúa la respuesta del Agente, respondiendo si es aceptable y tu retroalimentación."
    return prompt_usuario

gemini = OpenAI(
    api_key=os.getenv("GOOGLE_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"    
)

def evaluar_chat(respuesta, mensaje, historial) -> Evaluacion:
    mensajes = [{"role": "system", "content": prompt_sistema_evaluador}] + [{"role": "user", "content": evaluar_conversacion(mensaje, historial, respuesta)}]
    respuesta_eval = gemini.beta.chat.completions.parse(model="gemini-2.5-flash", messages=mensajes, response_format=Evaluacion)
    return respuesta_eval.choices[0].message.parsed

def reejecutar(respuesta, mensaje, historial, retroalimentacion):
    prompt_sistema_actualizado = prompt_sistema + "\n\n## Respuesta anterior rechazada\nAcabas de intentar responder, pero el control de calidad rechazó tu respuesta\n"
    prompt_sistema_actualizado += f"## Tu respuesta intentada:\n{respuesta}\n\n"
    prompt_sistema_actualizado += f"## Razón del rechazo:\n{retroalimentacion}\n\n"
    mensajes = [{"role": "system", "content": prompt_sistema_actualizado}] + historial + [{"role": "user", "content": mensaje}]
    respuesta_nueva = cliente_openai.chat.completions.create(model="gpt-4o-mini", messages=mensajes)
    return respuesta_nueva.choices[0].message.content


def chatear(mensaje, historial):
    sistema = prompt_sistema
    mensajes = [{"role": "system", "content": sistema}] + historial + [{"role": "user", "content": mensaje}]
    respuesta = cliente_openai.chat.completions.create(model="gpt-4o-mini", messages=mensajes)
    respuesta_chat = respuesta.choices[0].message.content

    evaluacion = evaluar_chat(respuesta_chat, mensaje, historial)
    
    if evaluacion.es_aceptable:
        print("Pasó la evaluación - devolviendo respuesta")
    else:
        print("Falló la evaluación - reintentando")
        print(evaluacion.retroalimentacion)
        respuesta_chat = reejecutar(respuesta_chat, mensaje, historial, evaluacion.retroalimentacion)       
    return respuesta_chat

gr.ChatInterface(chatear).launch()