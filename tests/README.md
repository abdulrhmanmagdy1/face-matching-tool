# Tests

```bash
pip install -r requirements.txt pytest
pytest
```

The first run downloads the face models (~290 MB) unless they are already
cached or `FMT_MODELS_DIR` points to them. Model-dependent tests are skipped
when the models cannot be obtained (for example, offline).

## Test images (`data/`)

Official U.S. government portraits, downscaled to 300 px wide. As works of the
U.S. federal government they are in the public domain.

| File | Source (Wikimedia Commons) | Author |
|------|----------------------------|--------|
| `obama_2009.jpg` | [Official_portrait_of_Barack_Obama.jpg](https://commons.wikimedia.org/wiki/File:Official_portrait_of_Barack_Obama.jpg) | Pete Souza, The White House |
| `obama_2012.jpg` | [President_Barack_Obama.jpg](https://commons.wikimedia.org/wiki/File:President_Barack_Obama.jpg) | Pete Souza, The White House |
| `biden_2021.jpg` | [Joe_Biden_presidential_portrait.jpg](https://commons.wikimedia.org/wiki/File:Joe_Biden_presidential_portrait.jpg) | Adam Schultz, The White House |

The web app's sample photos (`web/static/samples/person-a.jpg` and
`person-b.jpg`) are copies of `obama_2009.jpg` and `biden_2021.jpg`;
`tight-crop.jpg` and `sideways.jpg` are a face crop and a 90-degree turn of
`obama_2012.jpg`; `blurry.jpg` is generated noise with no face.
