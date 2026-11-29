import pandas as pd
import re

from pathlib import Path


class CargarEfectivoIBKR:
    """
    Clase para cargar los datos de efectaivo en formato CSV de cartera/posiciones diarias:
    ibkr_cartera_efectivo.csv
    """
    
    MAPEO_COLUMNAS: dict[str, str] = {
        "ToDate": "to_date",
        "CurrencyPrimary": "currency_primary",
        "EndingSettledCash": "ending_settled_cash",
        "EndingSettledCashSecurities": "ending_settled_cash_securities",
        "EndingSettledCashCommodities": "ending_settled_cash_commodities",
        "EndingCash": "ending_cash",
        "EndingCashSecurities": "ending_cash_securities",
        "EndingCashCommodities": "ending_cash_commodities",
        "Dividends": "dividends",
        "DividendsSecurities": "dividends_securities",
        "DividendsCommodities": "dividends_commodities",
        "DividendsMTD": "dividends_mtd",
        "DividendsYTD": "dividends_ytd",
    }

    COLUMNAS_NUMERICAS: list[str] = [
        "ending_settled_cash",
        "ending_settled_cash_securities",
        "ending_settled_cash_commodities",
        "ending_cash",
        "ending_cash_securities",
        "ending_cash_commodities",
        "dividends",
        "dividends_securities",
        "dividends_commodities",
        "dividends_mtd",
        "dividends_ytd",
    ]

    ESQUEMA_COLUMNAS: list[str] = [
        "fecha",
        "currency_primary",
        "ending_settled_cash",
        "ending_settled_cash_securities",
        "ending_settled_cash_commodities",
        "ending_cash",
        "ending_cash_securities",
        "ending_cash_commodities",
        "dividends",
        "dividends_securities",
        "dividends_commodities",
        "dividends_mtd",
        "dividends_ytd",
        "año",
    ]

    def __init__(self, fichero: str) -> None:
        self.fichero = fichero
        self.df: pd.DataFrame | None = None
        self.fecha: str | None = self.extraer_fecha()

    def extraer_fecha(self) -> str | None:
        """Determina la fecha contable del fichero (YYYYMMDD).
        Si el CSV contiene 'ToDate', toma esa fecha directamente.
        Si no, extrae la fecha del nombre del fichero.

        Returns:
            str | None: fecha en formato YYYYMMDD
        """
        try:
            if isinstance(self.fichero, (str, Path)) and Path(self.fichero).is_file():
                df_preview = pd.read_csv(self.fichero, nrows=1)
                if "ToDate" in df_preview.columns and not df_preview.empty:
                    val = df_preview["ToDate"].iloc[0]
                    return str(val).split(".")[0].strip()
        except Exception:
            pass

        nombre = Path(self.fichero).name if isinstance(self.fichero, (str, Path)) else getattr(self.fichero, "name", "")
        coincidencia = re.search(r"(\d{8})", nombre)
        return coincidencia.group(1) if coincidencia else None

    def leer_fichero(self) -> pd.DataFrame:
        """Lee el fichero CSV de efectivo de IBKR y lo almacena en self.df.

        Returns:
            pd.DataFrame: Dataframe con los datos del fichero cargado
        """
        self.df = pd.read_csv(self.fichero)
        return self.df

    def limpiar_datos(self) -> pd.DataFrame:
        """Limpia, normaliza tipos y asegura el esquema fijo aunque falten columnas opcionales.

        Returns:
            pd.DataFrame: estructura limpia procedente del CSV
        """
        if self.df is None:
            self.leer_fichero()

        if "ToDate" in self.df.columns and not self.df.empty:
            val = self.df["ToDate"].iloc[0]
            self.fecha = str(val).split(".")[0].strip()

        if not self.fecha:
            self.fecha = self.extraer_fecha()

        if not self.fecha:
            raise ValueError(f"No se pudo extraer la fecha (YYYYMMDD) del fichero: {self.fichero}")

        # Renombrar columnas al estándar del proyecto
        self.df = self.df.rename(columns=self.MAPEO_COLUMNAS)

        # Convertir columnas numéricas y crear con 0.0 las opcionales que falten (ej. DividendsMTD/YTD)
        for col in self.COLUMNAS_NUMERICAS:
            if col in self.df.columns:
                self.df[col] = pd.to_numeric(self.df[col], errors="coerce").fillna(0.0)
            else:
                self.df[col] = 0.0

        # Limpiar espacios en la divisa
        if "currency_primary" in self.df.columns:
            self.df["currency_primary"] = self.df["currency_primary"].astype(str).str.strip()

        # Añadir fecha contable y año para la partición del Parquet
        self.df["fecha"] = pd.to_datetime(self.fecha, format="%Y%m%d")
        self.df["año"] = self.df["fecha"].dt.year.astype(int)

        # Ordenar columnas según esquema fijo
        self.df = self.df[self.ESQUEMA_COLUMNAS]

        return self.df