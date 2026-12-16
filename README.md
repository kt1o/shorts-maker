# shorts-maker

**Paste a YouTube link — get a batch of ready vertical clips (1080×1920) with animated subtitles for YouTube Shorts, TikTok and Instagram Reels.**

A desktop app (Python backend + web UI in a native window) that does the whole pipeline a short-form editor does by hand:

- **Download** via yt-dlp, or take a local file.
- **Transcribe** with faster-whisper, with a timestamp for every word.
- **Cut ads and filler** using the SponsorBlock database and text patterns (promo codes, "link in the description"); the LLM can flag ads too.
- **Find the best moments**: an LLM (Claude, DeepSeek, anything OpenAI-compatible, or a local Ollama model) reads the transcript and picks complete segments with a strong hook, also using YouTube's "most replayed" graph. Without an LLM it falls back to a heuristic (speech pace, emotion, questions, replay graph).
- **Reframe to 9:16**: a virtual camera follows faces (YuNet detector) with smooth easing and hard switches on scene cuts; no face (games, slides, screen) → the full frame on a blurred background.
- **Jump-cuts**: removes pauses without clicks at the joins.
- **Subtitles** in Montserrat, 2–3 words at a time, the current word highlighted and "popping" (4 styles), plus a hook title at the start.
- **Optional voice hook**: the LLM writes a teaser line, TTS (Edge, ElevenLabs, Yandex SpeechKit or Piper) reads it right before the moment.
- **Covers**: picks the sharpest, brightest frame (with a face if there is one) and adds big text.
- **Loudness** normalized to −14 LUFS; titles, descriptions and hashtags generated for each clip.

The app has a queue, history (re-render in another style without re-downloading or re-transcribing), a clip editor with a timeline, and a publishing board that shuffles clips from different videos and tracks what's posted on each platform. A CLI is kept too: `python -m shortsmaker <url>`.

**Stack:** Python, faster-whisper, yt-dlp, OpenCV, ffmpeg + libass, LLM APIs, edge-tts / ElevenLabs / SpeechKit, UI in HTML/CSS/JS served by a local HTTP server inside a pywebview window.

**Quick start (Windows):** install Python 3.10+, run `setup.bat` (it installs ffmpeg, Deno and dependencies and makes a desktop shortcut), open **Shorts Maker**, add an LLM key in Settings (optional).

**[Полное описание на русском ↓](#shorts-maker-по-русски)**

---

# shorts-maker по-русски

Кидаешь ссылку на YouTube — получаешь пачку вертикальных роликов 1080×1920 с субтитрами для Shorts, TikTok и Reels.

Что программа делает сама:

1. **Качает видео** через yt-dlp (или берёт локальный файл).
2. **Распознаёт речь** через Whisper с таймкодом каждого слова.
3. **Вырезает рекламу и «воду»**: размечает по базе SponsorBlock (спонсорка, «подпишись», заставки, оффтоп) и по тексту (промокоды, «ссылка в описании» и т.п.). Если подключена нейросеть, она тоже ищет рекламу.
4. **Ищет интересные моменты**: нейросеть читает транскрипт и выбирает законченные куски с цепляющим началом. Ещё она учитывает график «самые пересматриваемые» с YouTube. Без нейросети работает эвристика по темпу речи, эмоциям, вопросам и тому же графику.
5. **Кадрирует в 9:16**: камера следит за лицом, плавно доводит, на склейках переключается сразу. Если лица нет (игры, слайды, экран), видео ставится целиком на размытый фон.
6. **Вырезает паузы** (jump-cuts): ролик становится динамичнее, звук на стыках без щелчков.
7. **Ставит субтитры** крупным Montserrat по 2–3 слова. Текущее слово подсвечивается и «подпрыгивает». В начале появляется плашка с цепляющим заголовком.
8. **Выравнивает громкость** под -14 LUFS, как требуют площадки.
9. Пишет `publish.txt`: название, описание и хэштеги для каждого ролика.

## Установка (Windows)

1. Поставь Python 3.10+ с [python.org](https://www.python.org/downloads/) и отметь галочку **Add python.exe to PATH**.
2. Запусти `setup.bat`. Он сам поставит ffmpeg, Deno (нужен yt-dlp для YouTube) и все библиотеки, а на рабочем столе создаст ярлык **Shorts Maker**.
3. Открой приложение и в **Настройках** выбери нейросеть и вставь ключ (кнопка «Проверить» покажет, работает ли он, и баланс DeepSeek). Без ключа тоже работает, только проще.

## Приложение

Запускается ярлыком **Shorts Maker** (или `app.bat`) и открывается в отдельном окне:

- **Новое видео**: вставь одну или несколько ссылок (или выбери файлы), задай количество и длину роликов, кадр, обработку и стиль субтитров. Превью стилей анимированное.
- **Очередь**: видео обрабатываются по очереди. Видно этапы, прогресс, сколько роликов уже готово и журнал. Любую задачу можно отменить.
- **История**: все обработанные видео с превью. Из истории можно перерендерить всё в другом стиле или заново найти моменты, без повторного скачивания и распознавания.
- **Ролики**: плеер для каждого шортса, оценка вирусности, причина выбора. «Изменить» открывает редактор: исходное видео с таймлайном, точная подгонка начала и конца («Поставить сюда», ±0.2 с), название, плашка, описание, хэштеги, отдельный стиль и кадр для этого ролика. Одной кнопкой можно скопировать текст для публикации. Кнопки Shorts / TikTok / Reels копируют текст, показывают файл в папке и открывают страницу загрузки.

- **Озвучка-завязка**: включается переключателем. Нейросеть придумывает фразу («Смотри, что будет, если…»), голос Microsoft Edge её читает, фраза звучит на кадрах прямо перед моментом с приглушённым оригиналом и дублируется субтитрами. Голос и скорость выбираются в Настройках, фразу любого ролика можно поправить и прослушать в редакторе.
- **Обложки**: для каждого ролика рядом с видео сохраняется `…_cover.jpg` 1080×1920. Программа выбирает самый чёткий и яркий кадр (с лицом, если оно есть), делает цвета сочнее и пишет крупный текст. `*Слово*` в звёздочках выделяется цветом. В редакторе обложку можно пересобрать из любого кадра, с другим текстом или в другом стиле.
- **Публикация**: все готовые шортсы из всех видео в одной очереди. «Перемешать» расставляет их так, чтобы ролики одного видео не шли подряд. Порядок можно менять перетаскиванием. Кнопки площадок копируют тексты, показывают файл и открывают страницу загрузки. Отметки «выложено» ставятся отдельно для Shorts, TikTok и Reels, а опубликованные ролики уходят в отдельный список.

Консольный режим тоже остался: `run.bat` или `python -m shortsmaker ...`.

macOS/Linux: `./setup.sh`, потом `./run.sh "https://youtu.be/..."`.

## Примеры

```bash
python -m shortsmaker "https://www.youtube.com/watch?v=XXXX"                 # 5 роликов по 20–60 с
python -m shortsmaker "https://youtu.be/XXXX" -n 8 --style neon --max 45
python -m shortsmaker "https://youtu.be/XXXX" --layout blur                 # игры/экран: без кропа
python -m shortsmaker "D:\Видео\стрим.mp4" --lang ru --whisper medium
```

### Проверить и поправить выбор моментов перед рендером

```bash
python -m shortsmaker "https://youtu.be/XXXX" --plan-only
# правишь work\<id>\plan.json: s/e (секунды), hook (плашка), title
python -m shortsmaker "https://youtu.be/XXXX"            # возьмёт твой план
python -m shortsmaker "https://youtu.be/XXXX" --only 2,4 # перерендерить только 2 и 4
```

Всё тяжёлое (видео, транскрипт, план) кэшируется в `work/`. Повторный запуск с другим стилем субтитров займёт пару минут, а не час.

## Стили субтитров (`--style`)

| стиль | как выглядит |
|---|---|
| `bold` (по умолч.) | КАПС, 2–3 слова, текущее жёлтое с «попом» |
| `neon` | ещё крупнее, 1–2 слова, кислотно-зелёный акцент |
| `karaoke` | фраза целиком: сказанное белым, текущее жёлтым, будущее серым |
| `single` | по одному слову огромным шрифтом |

Цвета и размеры правятся в `shortsmaker/subtitles.py` → `PRESETS`.

## Главные опции

| опция | что делает |
|---|---|
| `-n 5` | сколько роликов |
| `--min 20 --max 60` | длина роликов в секундах |
| `--layout auto/crop/blur` | кроп по лицу или видео на размытом фоне (auto выбирает сам) |
| `--whisper small/medium/large-v3-turbo` | точность распознавания. Для русского на CPU лучше `medium` (медленнее) |
| `--encoder nvenc/qsv/amf` | кодировать на видеокарте NVIDIA/Intel/AMD — в разы быстрее |
| `--height 1440` | качать в лучшем качестве, кроп будет чётче |
| `--no-hook` / `--no-jumpcuts` / `--keep-ads` | отключить плашку / вырезку пауз / вырезку рекламы |
| `--pause 0.6` | паузы длиннее этого (с) вырезаются |
| `--cookies-from chrome` | если YouTube пишет «подтвердите, что вы не бот» |
| `--llm none` | не использовать нейросеть, даже если ключ есть |

## Скорость

Самое долгое — распознавание речи. На процессоре модель `small` обрабатывает час видео примерно за 15–30 минут. С видеокартой NVIDIA выходит в 5–10 раз быстрее: `--device cuda` включится сам, если стоят CUDA 12 и cuDNN 9. На Windows проще всего положить DLL из [Purfview/whisper-standalone-win](https://github.com/Purfview/whisper-standalone-win/releases) рядом с python.exe в `.venv\Scripts`. Если GPU не заведётся, программа сама откатится на процессор.

## Если что-то не так

- **yt-dlp ругается на YouTube**: `pip install -U "yt-dlp[default]"` и проверь, что стоит Deno (`deno --version`). Если просит войти — добавь `--cookies-from chrome`.
- **Субтитры не тем шрифтом**: шрифты лежат в `fonts/`, ffmpeg должен быть с libass (сборка Gyan из setup.bat подходит).
- **Кроп отрезает второго человека** (подкаст на двоих широким планом): используй `--layout blur`.

## Структура

```
shortsmaker/
  download.py    yt-dlp, метаданные, график пересмотров
  transcribe.py  faster-whisper, громкость
  sponsors.py    SponsorBlock + детектор рекламы по тексту
  highlights.py  LLM / эвристика, выравнивание по границам фраз
  reframe.py     детектор лиц YuNet, склейки, виртуальная камера
  subtitles.py   ASS-субтитры с пословной подсветкой
  render.py      jump-cuts, кроп, размытый фон, громкость, кодирование
  cli.py         всё вместе
```

Шрифт Montserrat распространяется под лицензией SIL OFL (`fonts/OFL.txt`).

Модель детектора лиц `models/face_detection_yunet_2023mar.onnx` взята из [OpenCV Zoo](https://github.com/opencv/opencv_zoo) (MIT).
