"""
Test unitario para la clase CargarEfectivoIBKR

Este archivo contiene tests unitarios para validar el funcionamiento de:
- Inicialización y extracción de fecha a partir de ToDate en el CSV (o nombre de fichero)
- Lectura de ficheros CSV de informe de efectivo de Interactive Brokers
- Limpieza, renombrado y conversión numérica de saldos y dividendos
- Protección ante columnas opcionales ausentes (DividendsMTD, DividendsYTD)
- Manejo de excepciones cuando la fecha no es válida
"""

import pytest
import pandas as pd
from pathlib import Path
from src.cargar_datos_efectivo_ibkr import CargarEfectivoIBKR


@pytest.fixture
def csv_efectivo_completo_content() -> str:
    """Fixture: CSV de efectivo con todas las columnas (incluidas DividendsMTD y DividendsYTD)."""
    return (
        '"ToDate","CurrencyPrimary","EndingSettledCash","EndingSettledCashSecurities",'
        '"EndingSettledCashCommodities","EndingCash","EndingCashSecurities","EndingCashCommodities",'
        '"Dividends","DividendsSecurities","DividendsCommodities","DividendsMTD","DividendsYTD"\n'
        '"20261123","BASE_SUMMARY","3.005675997","3.005675997","0","3.005675997","3.005675997","0","0","0","0","0.3816534","1.0630059"\n'
        '"20261123","EUR","3.005675997","3.005675997","0","3.005675997","3.005675997","0","0","0","0","0.3","0.3"\n'
        '"20261123","USD","0","0","0","0","0","0","0","0","0","0.09","0.86"\n'
    )


@pytest.fixture
def csv_efectivo_sin_opcionales_content() -> str:
    """Fixture: CSV de efectivo sin las columnas opcionales DividendsMTD ni DividendsYTD."""
    return (
        '"ToDate","CurrencyPrimary","EndingSettledCash","EndingSettledCashSecurities",'
        '"EndingSettledCashCommodities","EndingCash","EndingCashSecurities","EndingCashCommodities",'
        '"Dividends","DividendsSecurities","DividendsCommodities"\n'
        '"20261116","BASE_SUMMARY","28.525094309","28.525094309","0","3.005675997","3.005675997","0","0","0","0"\n'
        '"20261116","EUR","28.525094309","28.525094309","0","3.005675997","3.005675997","0","0","0","0"\n'
    )


@pytest.fixture
def mock_csv_efectivo_completo(csv_efectivo_completo_content: str, tmp_path: Path) -> Path:
    """Fixture: Archivo CSV temporal completo."""
    csv_file = tmp_path / "ibkr_informe_efectivo_20261123.csv"
    csv_file.write_text(csv_efectivo_completo_content, encoding="utf-8")
    return csv_file


@pytest.fixture
def mock_csv_efectivo_sin_opcionales(csv_efectivo_sin_opcionales_content: str, tmp_path: Path) -> Path:
    """Fixture: Archivo CSV temporal sin columnas opcionales."""
    csv_file = tmp_path / "ibkr_informe_efectivo_20261116.csv"
    csv_file.write_text(csv_efectivo_sin_opcionales_content, encoding="utf-8")
    return csv_file


# ============================================================================
# TESTS PARA __init__ Y EXTRACCIÓN DE FECHA
# ============================================================================

def test_init_cargar_efectivo_ibkr(mock_csv_efectivo_completo: Path) -> None:
    """Verifica inicialización y extracción de fecha desde ToDate."""
    cargador = CargarEfectivoIBKR(str(mock_csv_efectivo_completo))
    assert cargador.fichero == str(mock_csv_efectivo_completo)
    assert cargador.df is None
    assert cargador.fecha == "20261123"


def test_extraer_fecha_desde_nombre_si_falta_todate(tmp_path: Path) -> None:
    """Si el CSV no tiene columna ToDate, extrae la fecha del nombre del fichero."""
    archivo = tmp_path / "ibkr_informe_efectivo_20261120.csv"
    archivo.write_text('"CurrencyPrimary","EndingCash"\n"EUR","10.0"\n', encoding="utf-8")
    cargador = CargarEfectivoIBKR(str(archivo))
    assert cargador.fecha == "20261120"


def test_extraer_fecha_sin_fecha(tmp_path: Path) -> None:
    """Si no hay ToDate ni fecha en el nombre, devuelve None."""
    archivo_sin_fecha = tmp_path / "efectivo.csv"
    archivo_sin_fecha.write_text("dummy", encoding="utf-8")
    cargador = CargarEfectivoIBKR(str(archivo_sin_fecha))
    assert cargador.fecha is None


# ============================================================================
# TESTS PARA leer_fichero Y limpiar_datos
# ============================================================================

def test_leer_fichero(mock_csv_efectivo_completo: Path) -> None:
    cargador = CargarEfectivoIBKR(str(mock_csv_efectivo_completo))
    df = cargador.leer_fichero()
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 3
    assert "CurrencyPrimary" in df.columns


def test_limpiar_datos_error_sin_fecha(tmp_path: Path) -> None:
    archivo_sin_fecha = tmp_path / "efectivo.csv"
    archivo_sin_fecha.write_text("dummy", encoding="utf-8")
    cargador = CargarEfectivoIBKR(str(archivo_sin_fecha))

    with pytest.raises(ValueError) as excinfo:
        cargador.limpiar_datos()

    assert "No se pudo extraer la fecha" in str(excinfo.value)


def test_limpiar_datos_esquema_completo(mock_csv_efectivo_completo: Path) -> None:
    """Verifica esquema exacto, tipos y valores con todas las columnas presentes."""
    cargador = CargarEfectivoIBKR(str(mock_csv_efectivo_completo))
    df = cargador.limpiar_datos()

    assert list(df.columns) == CargarEfectivoIBKR.ESQUEMA_COLUMNAS
    assert len(df) == 3
    assert df["fecha"].iloc[0] == pd.Timestamp("2026-11-23")
    assert df["año"].iloc[0] == 2026

    base = df[df["currency_primary"] == "BASE_SUMMARY"].iloc[0]
    assert base["ending_settled_cash"] == pytest.approx(3.005675997)
    assert base["ending_cash"] == pytest.approx(3.005675997)
    assert base["dividends_mtd"] == pytest.approx(0.3816534)
    assert base["dividends_ytd"] == pytest.approx(1.0630059)


def test_limpiar_datos_sin_columnas_opcionales(mock_csv_efectivo_sin_opcionales: Path) -> None:
    """Verifica que si faltan DividendsMTD o DividendsYTD se rellenen con 0.0."""
    cargador = CargarEfectivoIBKR(str(mock_csv_efectivo_sin_opcionales))
    df = cargador.limpiar_datos()

    assert list(df.columns) == CargarEfectivoIBKR.ESQUEMA_COLUMNAS
    assert len(df) == 2
    assert df["fecha"].iloc[0] == pd.Timestamp("2026-11-16")

    base = df[df["currency_primary"] == "BASE_SUMMARY"].iloc[0]
    assert base["ending_settled_cash"] == pytest.approx(28.525094309)
    assert base["ending_cash"] == pytest.approx(3.005675997)
    assert base["dividends_mtd"] == 0.0
    assert base["dividends_ytd"] == 0.0


def test_limpiar_datos_valores_no_numericos(tmp_path: Path) -> None:
    """Verifica que valores no numéricos o vacíos en columnas numéricas se conviertan a 0.0."""
    csv_invalido = (
        '"ToDate","CurrencyPrimary","EndingSettledCash","EndingCash"\n'
        '"20261123","EUR","N/A",""\n'
    )
    archivo = tmp_path / "ibkr_informe_efectivo_20261123.csv"
    archivo.write_text(csv_invalido, encoding="utf-8")

    cargador = CargarEfectivoIBKR(str(archivo))
    df = cargador.limpiar_datos()

    assert df["ending_settled_cash"].iloc[0] == 0.0
    assert df["ending_cash"].iloc[0] == 0.0
    assert df["dividends"].iloc[0] == 0.0
