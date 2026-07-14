# Bandeja de entrada de material aportado por el usuario

**Propósito:** carpeta donde el usuario deposita libros o artículos adquiridos legalmente (compras, préstamos digitales con licencia, copias de autor recibidas) para que un agente los audite e incorpore.

## Reglas

1. **Solo material legal.** No se aceptan copias pirateadas, mirrors dudosos ni PDF de procedencia desconocida; si la procedencia no puede declararse, el archivo se rechaza.
2. **Nombre del archivo:** `Autor_Anio_Titulo_corto.pdf` (sin espacios; ej. `Tsay_2010_Analysis_Financial_Time_Series_3ed.pdf`).
3. **Declara la procedencia** creando junto al PDF un archivo `NOMBRE.provenance.txt` con: dónde se adquirió (tienda/biblioteca/autor), fecha, formato original y titular de la licencia.
4. **SHA-256:** opcionalmente calcúlalo tú mismo (`Get-FileHash -Algorithm SHA256 archivo.pdf` en PowerShell); si no, lo calculará el agente al auditar.
5. **Nada entra automáticamente a la bibliografía canónica.** Un agente debe: verificar edición/ISBN/autoría, evaluar sesgos comerciales y utilidad, asignar prioridad, registrar en `sources_manifest.csv`, crear/actualizar la nota y citar en `docs/references/BIBLIOGRAPHY.md`. Los libros recomendados en grupos o videos se evalúan con ese mismo flujo — no se aceptan por recomendación.
6. **Este material NO se sube a ningún repositorio** (público o privado) salvo licencia explícita que lo permita: `.gitignore` excluye toda la carpeta excepto este README.
7. Tras la auditoría, el archivo se mueve de `inbox/` a `bibliografia/user_provided/` y queda solo en tu máquina.
