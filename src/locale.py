import json


class Locale:
    def __init__(self, locale: str | None) -> None:
        self.locale = locale or "en"
        self.textos = self._cargar_textos()

    def _cargar_textos(self) -> dict:
        candidatos = [self.locale]
        idioma_base = self.locale.replace("_", "-").split("-")[0].lower()
        if idioma_base not in candidatos:
            candidatos.append(idioma_base)

        for codigo in candidatos:
            try:
                with open(f"./i18n/{codigo}.json", "r", encoding="utf-8") as f:
                    return json.load(f)
            except FileNotFoundError:
                continue

        with open("./i18n/en.json", "r", encoding="utf-8") as f:
            return json.load(f)
