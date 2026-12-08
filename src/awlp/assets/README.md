# Cat recordings

The four WAV clips are excerpts from *Meow of a pleading cat* by Heismark. The author dedicated the recording to the public domain. The original and licensing statement are available on [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Meow_of_a_pleading_cat.oga).

| Asset | Time in the source |
|---|---|
| meow-0.wav | 0.28–1.52 s |
| meow-1.wav | 3.70–4.77 s |
| meow-2.wav | 6.68–7.57 s |
| meow-3.wav | 9.43–10.18 s |

The source was converted to 24 kHz mono PCM16. Cleanup used a gentle band-pass filter (105 Hz to 7.2 kHz) and spectral noise reduction based on the quiet intervals at 1.90–3.15 s and 5.20–6.30 s. Each clip has a 10 ms fade-in and a 25 ms fade-out, and its peak is normalized. Timing and pitch were preserved.

Rebuild from the [archived original](../../../experiments/assets/pleading-cat.oga) using the reference preparation environment. The script reports SHA-256 hashes and noise reduction before peak normalization. Preparation dependencies are needed only to rebuild the recordings.

```sh
python -m pip install -r experiments/requirements-meow-prep.txt
python experiments/prepare_meow_assets.py --out runs/rebuilt-meows
```

## Four additional calls

The `natural-meow` carrier uses all eight clips. The additional calls share the 24 kHz PCM16 format and preserve their recording speed. Preparation resamples the sources, applies a source-specific band-pass and a spectral noise estimate taken from quieter intervals, then trims, fades and sets the peak to 14,000.

| Asset | Source excerpt | Original and attribution |
|---|---|---|
| meow-4.wav | 4.615–5.555 s | [GettingOutImpatient.ogg](https://commons.wikimedia.org/wiki/File:GettingOutImpatient.ogg), Heismark, public domain |
| meow-5.wav | 6.185–7.205 s | [GettingOutImpatient.ogg](https://commons.wikimedia.org/wiki/File:GettingOutImpatient.ogg), Heismark, public domain |
| meow-6.wav | 0.000–0.993 s | [Maullido de gata hembra.ogg](https://commons.wikimedia.org/wiki/File:Maullido_de_gata_hembra.ogg), George Miquilena, CC0 1.0 |
| meow-7.wav | 0.095–0.810 s | [Maullido de gata hembra joven.ogg](https://commons.wikimedia.org/wiki/File:Maullido_de_gata_hembra_joven.ogg), George Miquilena, CC0 1.0 |

Originals are archived under `experiments/assets/`. The prep script checks their SHA-256 and reports the filters, measurement windows and output hashes.

```sh
python experiments/prepare_natural_meows.py --out runs/rebuilt-natural-meows
```

The optional `brief-meow` profile uses the first 420 ms of each gently filtered clip at 24 kHz. Its additional 25 ms edge fades do not resample the clips. The same credits and usage terms apply.
