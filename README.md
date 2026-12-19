# Bird Whistle

Turn any song into a whistle your bird can learn.

Drop in a song and Bird Whistle finds the tune, then whistles it back using the sound of a real human whistle.

![Bird Whistle](docs/screenshot.png)

## What It Does

- Opens most music and video files: MP3, M4A, FLAC, WAV, OGG, MP4 and more
- Follows the singer, and the music in the parts where nobody is singing
- Moves the tune to a range that suits your bird: cockatiel, budgie, conure, African grey, starling and others
- Slows the song down, shortens it or repeats it for practice
- Can use your own whistle, so your bird hears a sound it already knows

## Install (Windows)

1. Install [Python 3.12](https://www.python.org/downloads/).
2. Download `BirdWhistle.zip` from the [latest release](https://github.com/skitzellez/BirdWhistle/releases/latest) and unzip it.
3. Run `Install.bat` once. It downloads what the app needs and uses about 1.5 GB of space.
4. Open `Bird Whistle.bat`.

The first song also downloads the music splitter, so you need to be online for that one. Your songs stay on your PC.

Finished whistles are saved in `Music\Bird Whistles`.

The app runs on the processor by default. If you have an NVIDIA card, installing a CUDA build of [PyTorch](https://pytorch.org/get-started/locally/) in the `venv` folder makes it faster.

## Credits

- [Demucs](https://github.com/adefossez/demucs) separates the singing from the music (MIT)
- [torchcrepe](https://github.com/maxrmorrison/torchcrepe) follows the singer's pitch (MIT)
- [Basic Pitch](https://github.com/spotify/basic-pitch) by Spotify finds the notes in the music (Apache-2.0)
- [PyTorch](https://pytorch.org), [PyAV](https://github.com/PyAV-Org/PyAV), [ONNX Runtime](https://onnxruntime.ai), [librosa](https://librosa.org), [python-soundfile](https://github.com/bastibe/python-soundfile), [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) and [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2)
- Whistle recordings: "Whistling la donna a mobile" by Stanislav Kozlovskiy (CC BY-SA 4.0) and "Unidentified Tune" by El aprendelenguas (public domain), both from Wikimedia Commons. Details are in [voices/CREDITS.txt](voices/CREDITS.txt).

## License

The code is open source under the [MIT License](LICENSE). The recordings in `voices` keep their own licenses.

Only use songs you have the right to use.
