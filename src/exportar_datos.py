import pandas as pd
import os
import shutil

from pathlib import Path

from src.cargar_datos_bancarios import CargarFicheroBancario
from src.cargar_datos_ahorros import CargarFicheroAhorro
from src.cargar_datos_caja import CargarFicheroCaja
from src.cargar_datos_ibkr import CargarCarteraIBKR
from src.cargar_datos_efectivo_ibkr import CargarEfectivoIBKR
from src.config import RUTA_FINANZAS_PARQUET
from src.config import RUTA_CAJA_PARQUET
from src.config import RUTA_BOLSA_CARTERA
from src.config import RUTA_BOLSA_EFECTIVO
from src.config import DIR_RAW_IBKR


class ExportarDatos:
    def __init__(
        self,
        datos: CargarFicheroBancario
        | CargarFicheroAhorro
        | CargarFicheroCaja
        | CargarCarteraIBKR
        | CargarEfectivoIBKR,
        tipo: str,
        compañia: str | None = None,
    ) -> None:
        self.datos = datos
        self.tipo = tipo
        self.compañia = compañia

    def validar_año_mes(self) -> bool:
        """
        Valida que el año y el mes ya hayan sido procesados previamente para no volverlos a procesar

        Returns:
            bool: True si el año y el mes ya han sido procesados, False en caso contrario
        """
        try:
            df_existente = pd.read_parquet(RUTA_FINANZAS_PARQUET)
        except FileNotFoundError:
            return False

        # Obtengo los pares únicos del año y mes en los nuevos
        nuevos_periodos = self.datos.df[['año', 'mes']].drop_duplicates()

        # Objeto los meses y años actuales del fichero original
        periodos_existentes = df_existente[['año', 'mes']].drop_duplicates()

        # Paso a set para trabajar de forma eficiente
        set_existente = set(map(tuple, periodos_existentes.values))
        set_nuevos = set(map(tuple, nuevos_periodos.values))

        # Compruebo si hay pares nuevos
        return set_nuevos.issubset(set_existente)

    def validar_fecha(self, ruta_parquet: str | None = None) -> bool:
        """Valida la fecha del fichero de datos de IBKR para comprobar si ya está en la base de datos.

        Args:
            ruta_parquet (str | None, optional): Ruta al Parquet a comprobar. Si es None se deduce por self.tipo.

        Returns:
            bool: True si la fecha ya ha sido procesada, False en caso contrario
        """
        if self.datos.df is None or self.datos.df.empty:
            return False

        if ruta_parquet is None:
            ruta_parquet = RUTA_BOLSA_EFECTIVO if self.tipo == 'efectivo' else RUTA_BOLSA_CARTERA

        try:
            df_existente = pd.read_parquet(ruta_parquet)
        except FileNotFoundError:
            return False

        # Obtengo la fecha nueva
        nueva_fecha = self.datos.df['fecha'].max()

        # Compruebo si la fecha ya está
        return nueva_fecha in set(df_existente['fecha'])

    def _exportar_incremental_ibkr(self, ruta_parquet: str, clave_dedup: list[str]) -> int:
        """Consolida datos diarios de IBKR en un Parquet particionado por año con deduplicación."""
        if self.datos.df is None or self.datos.df.empty:
            return 0

        if self.validar_fecha(ruta_parquet):
            return 0

        try:
            df_existente = pd.read_parquet(ruta_parquet)
            df_final = pd.concat([df_existente, self.datos.df], ignore_index=True)
        except FileNotFoundError:
            df_final = self.datos.df

        df_final = df_final.drop_duplicates(subset=clave_dedup, keep='last')
        df_final = df_final.sort_values(by=clave_dedup).reset_index(drop=True)

        if os.path.exists(ruta_parquet):
            if os.path.isdir(ruta_parquet):
                shutil.rmtree(ruta_parquet)
            else:
                os.remove(ruta_parquet)

        df_final.to_parquet(
            ruta_parquet,
            engine="pyarrow",
            compression="snappy",
            index=False,
            partition_cols=['año'],
        )
        return 1

    def exportar_parquet(self) -> int:
        """
        Exporta los datos a un fichero parquet.

        Dependiendo del tipo de datos, se guardarán en uno u otro directorio.
        """
        # Aseguramos que el directorio principal de datos existe
        os.makedirs("data", exist_ok=True)

        if self.tipo == 'bancario':
            if self.validar_año_mes():
                return 0
            else:
                self.datos.df.to_parquet(
                    RUTA_FINANZAS_PARQUET,
                    engine="pyarrow",
                    compression="snappy",
                    partition_cols=["año", "mes"],
                    index=False,
                )
                return 1
        elif self.tipo == 'ahorro':
            # Borrar si ya existe para asegurar sobreescribir totalmente
            archivo = f"data/ahorros.{self.compañia}.parquet"
            if os.path.exists(archivo):
                if os.path.isdir(archivo):
                    shutil.rmtree(archivo)
                else:
                    os.remove(archivo)
            # Generar el parquet
            self.datos.df.to_parquet(
                archivo,
                engine="pyarrow",
                compression="snappy",
                index=False,
            )
        elif self.tipo == 'caja':
            # Borrar si ya existe para asegurar sobreescribir totalmente
            archivo = RUTA_CAJA_PARQUET
            if os.path.exists(archivo):
                if os.path.isdir(archivo):
                    shutil.rmtree(archivo)
                else:
                    os.remove(archivo)
            # Generar el parquet
            self.datos.df.to_parquet(
                archivo,
                engine="pyarrow",
                compression="snappy",
                index=False,
            )
        elif self.tipo == 'bolsa':
            return self._exportar_incremental_ibkr(RUTA_BOLSA_CARTERA, ['fecha', 'symbol'])
        elif self.tipo == 'efectivo':
            return self._exportar_incremental_ibkr(RUTA_BOLSA_EFECTIVO, ['fecha', 'currency_primary'])
        else:
            raise ValueError('Tipo de datos no reconocido. Debe ser de tipo "bancario", "ahorro", "caja", "bolsa" o "efectivo".')

    @staticmethod
    def procesar_ficheros_ibkr_cartera(directorio_raw: Path | str = DIR_RAW_IBKR) -> int:
        """Procesa todos los ficheros nuevos que no están incluidos previamente

        Args:
            directorio_raw (Path | str, optional): La ruta de los ficheros. Por defecto la dirección DIR_RAW_IBK.

        Returns:
            int: cantidad de ficheros procesados
        """
        directorio = Path(directorio_raw)

        if not directorio.exists():
            return 0

        ficheros_ordenados = sorted(directorio.glob("ibkr_cartera_operaciones_*.csv"))

        ficheros_procesados = 0
        for fichero in ficheros_ordenados:
            cargador = CargarCarteraIBKR(str(fichero))
            cargador.limpiar_datos()

            exportador = ExportarDatos(cargador, tipo='bolsa')
            ficheros_procesados += exportador.exportar_parquet()

        return ficheros_procesados

    @staticmethod
    def procesar_ficheros_ibkr_efectivo(directorio_raw: Path | str = DIR_RAW_IBKR) -> int:
        """Procesa todos los ficheros nuevos de efectivo de IBKR que no están incluidos previamente.

        Args:
            directorio_raw (Path | str, optional): La ruta de los ficheros. Por defecto DIR_RAW_IBKR.

        Returns:
            int: cantidad de ficheros procesados
        """
        directorio = Path(directorio_raw)

        if not directorio.exists():
            return 0

        ficheros_ordenados = sorted(directorio.glob("ibkr_informe_efectivo_*.csv"))

        ficheros_procesados = 0
        for fichero in ficheros_ordenados:
            cargador = CargarEfectivoIBKR(str(fichero))
            cargador.limpiar_datos()

            exportador = ExportarDatos(cargador, tipo='efectivo')
            ficheros_procesados += exportador.exportar_parquet()

        return ficheros_procesados
