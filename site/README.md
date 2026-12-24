# Documentation website

The live site is at **[heliacon.github.io/web-data-toolkit](https://heliacon.github.io/web-data-toolkit/)**.

This folder holds what builds it. Most of the text comes from other files in the repository, such as `docs`, `skills` and
`queries`, so a change there changes the site. Each push to `main` runs the tests, then builds and publishes the site.

To build it on your own computer:

```
python3 -m pip install -r site/requirements.txt
python3 site/build.py
```
