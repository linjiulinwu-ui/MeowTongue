# Contributing

Create a topic branch from main. Install with `python -m pip install -e ".[security]"`. Run `python -m unittest discover -s tests -v` and `awlp-demo --no-browser` before submitting. Include a minimal reproducer for a bug and record the OS, Python version and failing input.

Keep v1 token assignments stable. Propose wire changes in the specification with a golden vector and compatibility tests. For performance claims, publish the configuration, samples, model, seed, attempted trials and raw results. Changes are contributed under Apache-2.0.
