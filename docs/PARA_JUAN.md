# Script Coach: lo que necesitás para presentarlo

## El problema (1 párrafo)

Los estudiantes internacionales en EE. UU. presentan en clase y hacen entrevistas en inglés, y lo que los delata son pocos sonidos puntuales: la «th» de *think*, la «v» que sale «b», la «e» que metemos antes de *students*. Las apps que existen (ELSA, BoldVoice) te hacen practicar SUS frases, mandan tu voz a sus servidores y cobran suscripción. La noche antes de presentar no necesitás un curso: necesitás que alguien te corrija **tu propio guion**, sonido por sonido.

## Cómo arrancarla

1. Doble clic en `start.command` (carpeta `pronunciacion/`).
2. Se abre Chrome en `localhost:8765` (tu compu hace de servidor).
3. Cuando lo pida, **permitir micrófono**.

La primera vez tarda 2 o 3 minutos en instalar. Después no necesita internet.

## Checklist antes de la demo

- [ ] App abierta en Chrome y ya probada una vez (así el modelo está cargado).
- [ ] Micrófono: el de la compu o unos auriculares con micrófono; hacer una grabación de prueba.
- [ ] Lugar lo más silencioso posible; hablar a unos 30 cm del micrófono.
- [ ] Volumen de la compu alto (para «Hear it right»).
- [ ] No hace falta wifi una vez instalada.
- [ ] Plan B: si el micrófono falla en el escenario, mostrar el video de 60 s.

## La demo en vivo (60 segundos)

Es la pantalla v2: blanca, una cosa por pantalla, el círculo amarillo es tu voz. Son 5 pasos:

1. **(0–10 s)** «Mañana presento en clase. Pego lo que voy a decir, o elijo una situación.» Mostrás los chips (class, interview, networking, office hours, group project, new york, pitch: 38 frases). Tocás **pitch** (trae *I think this app can help three thousand students speak with confidence.*) y **next**.
2. **(10–20 s)** Tocás el **micrófono amarillo**, leés la frase con tu acento natural (el círculo se mueve con tu voz) y lo volvés a tocar.
3. **(20–25 s)** Sale **tu puntaje** en el círculo (ej. 87) y la frase con las palabras a arreglar en rojo («6 words to practice»). Tocás **let's fix them**.
4. **(25–50 s)** **Palabra por palabra, como Duolingo:** arriba una barra de progreso; aparece *think* gigante, el sonido /θ/ en rojo y «you said /t/, not /θ/» con el tip. Tocás **hear it** (la escuchás bien), después **say it**, decís **solo think** y tocás de nuevo. Si sale bien sube una barra verde «nailed it» → **continue**; si no, una roja «almost» → **try again** (graba de una). No hay que volver a leer toda la frase.
5. **(50–60 s)** Pantalla final: **tu patrón** («'th' said as t/d») y **practice next**: 3 frases elegidas para los sonidos que te costaron. Cerrás con: «Tu guion, cada sonido, y tu voz nunca sale de tu compu». Si te preguntan por los números, tocás **on-device** arriba a la derecha.

Tips:
- Si querés asegurar el rojo, decí *think* como «tink» a propósito la primera vez.
- En la demo no hace falta arreglar todas las palabras: arreglá *think* y cortá ahí, o tocá **skip** (aparece después de 3 intentos).
- Teclado: espacio prende y apaga el micrófono, enter es «continue». Así no tapás la pantalla con el mouse.
- Tocar una palabra roja en la pantalla del puntaje reproduce cómo la dijiste.

## El número, explicado simple

Lo medimos contra **5 expertos** que puntuaron cada sonido de 300 frases dichas por estudiantes no nativos (base pública speechocean762):

- **De cada 4 errores que marcan los expertos, agarramos 3** (75%). Y de los que **los 5 expertos** dieron por mal, agarramos casi 9 de cada 10 (86%).
- **Todavía marca de más:** 1 de cada 4 marcas rojas coincide con los expertos (24%). Igual es **casi 5 veces mejor que marcar al azar**. Parte es a propuesta: los expertos perdonan el acento y vos querés sonar claro.
- Va rápido: 300 frases en 38 segundos en una compu normal.
- Los números exactos están en el `README.md`, sección «Measured against human experts».

Cómo decirlo en el escenario: *"We measured it against 5 human experts on 300 sentences: we catch 3 out of 4 real mistakes, and 86% of the ones all five experts agree on."* Y si preguntan por la precisión, decí la verdad: hoy marca de más (1 de cada 4 rojos coincide), y es lo primero que mejoramos.

Cómo se eligió el modelo: probamos 2. Ganó uno entrenado con **hablantes no nativos** (L2-ARCTIC): con una voz nativa de prueba da 98/100 en vez de 85, y correlaciona mejor con los expertos.

## Qué falta / riesgos

- **Marca de más** (ver arriba). Riesgo en vivo: que marque algo que dijiste bien. Respuesta: «it's strict on purpose, you can drill it in 5 seconds».
- **Nunca se probó con tu micrófono**: probé con audios de voces sintéticas y con grabaciones reales de no nativos, no con tu voz. Hacé 1 prueba antes de las 12:30.
- **Solo probado contra hablantes de chino** (la base de expertos es casi toda de China, con chicos). No medimos todavía hablantes de español.
- **No mide entonación ni acento de la palabra** (qué sílaba va fuerte).
- **Ruido:** con mucho ruido de fondo empeora.
- **Licencia:** el modelo que usamos es Apache-2.0 (se puede usar comercialmente). El repo quedó con licencia MIT (la más abierta y común; se cambia en 1 minuto si preferís otra).

## Preguntas probables del jurado (con respuesta corta en inglés)

1. **Why not just use Whisper?**
   Whisper guesses *words* and auto-corrects you: say "tink" and it writes "think". We need the exact *sounds* you made, so we use a phoneme model that doesn't fix your mistakes.

2. **How do you know it works?**
   We tested it against speechocean762: 300 sentences, about 6,000 sounds, each scored by 5 experts. We catch 75% of the mistakes they flag and 86% of the ones all five agree on; our score ranks wrong vs. right sounds with an AUC of 0.83. Everything we tuned was tuned on the train split, never on the test.

3. **What about privacy?**
   Everything runs on your laptop. The audio stays in memory and is never saved or uploaded. No account, no API key.

4. **Business model?**
   Free and local for students. Revenue from universities: international student offices and career centers buy a version with class-presentation and interview scripts, plus progress for coaches.

5. **Does it work for other accents?**
   It checks against standard American English, so it works for any first language. What changes is *which* errors you make. Next we'll measure Spanish and Hindi speakers specifically.

6. **Why phonemes and not a simple score?**
   A score tells you you're at 72. A phoneme tells you *what* to fix: "your th sounds like a t, put your tongue between your teeth". That's actionable in 5 seconds.

7. **How is this different from BoldVoice or ELSA?**
   They teach you their lessons, in the cloud, with a subscription. BoldVoice's privacy policy says it stores voice samples to train its models. We coach *your own script*, locally, for free.

8. **What's next?**
   Fine-tune on expert-scored data to cut false alarms, word stress and rhythm, measure Spanish and Hindi speakers, and a phone version.

9. **Isn't the accent fingerprint stereotyping?**
   It doesn't guess where you're from. It names the patterns in your own errors and says which speaker groups usually have them, from the language-learning literature, so you know what to fix first.
