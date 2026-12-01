import json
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

    @staticmethod
    def _consolidar_parquet_ibkr(
        ruta_parquet: str,
        dfs_nuevos: list[pd.DataFrame],
        clave_dedup: list[str],
    ) -> None:
        """Consolida una lista de DataFrames nuevos en un Parquet particionado por año."""
        os.makedirs(Path(ruta_parquet).parent, exist_ok=True)

        try:
            df_existente = pd.read_parquet(ruta_parquet)
            df_final = pd.concat([df_existente, *dfs_nuevos], ignore_index=True)
        except FileNotFoundError:
            df_final = pd.concat(dfs_nuevos, ignore_index=True) if len(dfs_nuevos) > 1 else dfs_nuevos[0]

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

    def _exportar_incremental_ibkr(self, ruta_parquet: str, clave_dedup: list[str]) -> int:
        """Consolida datos diarios de IBKR en un Parquet particionado por año con deduplicación."""
        if self.datos.df is None or self.datos.df.empty:
            return 0

        if self.validar_fecha(ruta_parquet):
            return 0

        self._consolidar_parquet_ibkr(ruta_parquet, [self.datos.df], clave_dedup)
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
    def _obtener_ruta_manifest(ruta_parquet: str) -> Path:
        """Devuelve la ruta del fichero manifest asociado a un Parquet."""
        ruta = Path(ruta_parquet)
        return ruta.parent / f".{ruta.stem}_procesados.json"

    @staticmethod
    def _cargar_manifest(ruta_manifest: Path, parquet_existe: bool) -> dict[str, dict[str, int]]:
        """Carga el registro de ficheros procesados si existe el Parquet y el manifest."""
        if not (parquet_existe and ruta_manifest.exists()):
            return {}
        try:
            return json.loads(ruta_manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _guardar_manifest(ruta_manifest: Path, procesados: dict[str, dict[str, int]]) -> None:
        """Guarda en disco el registro actualizado de ficheros procesados."""
        os.makedirs(ruta_manifest.parent, exist_ok=True)
        ruta_manifest.write_text(json.dumps(procesados, indent=2), encoding="utf-8")

    @staticmethod
    def _procesar_ficheros_ibkr(
        directorio_raw: Path | str,
        patron: str,
        clase_cargador: type[CargarCarteraIBKR] | type[CargarEfectivoIBKR],
        ruta_parquet: str,
        clave_dedup: list[str],
    ) -> int:
        """Procesa por lotes los CSVs de IBKR pendientes usando un registro local para evitar relecturas."""
        directorio = Path(directorio_raw)
        if not directorio.exists():
            return 0

        ficheros_ordenados = sorted(directorio.glob(patron))
        if not ficheros_ordenados:
            return 0

        ruta_manifest = ExportarDatos._obtener_ruta_manifest(ruta_parquet)
        parquet_existe = os.path.exists(ruta_parquet)
        procesados = ExportarDatos._cargar_manifest(ruta_manifest, parquet_existe)

        ficheros_pendientes: list[tuple[Path, dict[str, int]]] = []
        for fichero in ficheros_ordenados:
            stat = fichero.stat()
            firma = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
            if procesados.get(fichero.name) != firma:
                ficheros_pendientes.append((fichero, firma))

        if not ficheros_pendientes:
            return 0

        fechas_existentes: set[pd.Timestamp] = set()
        if parquet_existe:
            df_fechas = pd.read_parquet(ruta_parquet, columns=["fecha"])
            fechas_existentes = set(df_fechas["fecha"])

        dfs_nuevos: list[pd.DataFrame] = []
        ficheros_procesados = 0

        for fichero, firma in ficheros_pendientes:
            cargador = clase_cargador(str(fichero))
            df_limpio = cargador.limpiar_datos()
            procesados[fichero.name] = firma

            if df_limpio.empty:
                continue

            nueva_fecha = df_limpio["fecha"].max()
            if nueva_fecha in fechas_existentes:
                continue

            dfs_nuevos.append(df_limpio)
            fechas_existentes.add(nueva_fecha)
            ficheros_procesados += 1

        if dfs_nuevos:
            ExportarDatos._consolidar_parquet_ibkr(ruta_parquet, dfs_nuevos, clave_dedup)

        ExportarDatos._guardar_manifest(ruta_manifest, procesados)

        return ficheros_procesados

    @staticmethod
    def procesar_ficheros_ibkr_cartera(directorio_raw: Path | str = DIR_RAW_IBKR) -> int:
        """Procesa todos los ficheros nuevos que no están incluidos previamente

        Args:
            directorio_raw (Path | str, optional): La ruta de los ficheros. Por defecto la dirección DIR_RAW_IBKR.

        Returns:
            int: cantidad de ficheros procesados
        """
        return ExportarDatos._procesar_ficheros_ibkr(
            directorio_raw=directorio_raw,
            patron="ibkr_cartera_operaciones_*.csv",
            clase_cargador=CargarCarteraIBKR,
            ruta_parquet=RUTA_BOLSA_CARTERA,
            clave_dedup=["fecha", "symbol"],
        )

    @staticmethod
    def procesar_ficheros_ibkr_efectivo(directorio_raw: Path | str = DIR_RAW_IBKR) -> int:
        """Procesa todos los ficheros nuevos de efectivo de IBKR que no están incluidos previamente.

        Args:
            directorio_raw (Path | str, optional): La ruta de los ficheros. Por defecto DIR_RAW_IBKR.

        Returns:
            int: cantidad de ficheros procesados
        """
        return ExportarDatos._procesar_ficheros_ibkr(
            directorio_raw=directorio_raw,
            patron="ibkr_informe_efectivo_*.csv",
            clase_cargador=CargarEfectivoIBKR,
            ruta_parquet=RUTA_BOLSA_EFECTIVO,
            clave_dedup=["fecha", "currency_primary"],
        )
