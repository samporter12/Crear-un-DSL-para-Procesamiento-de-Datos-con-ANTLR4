from antlr4 import *
from generated.CSVLexer import CSVLexer
from generated.CSVParser import CSVParser
from generated.CSVListener import CSVListener
import json

class AnalizadorCalificaciones(CSVListener):
    """
    Listener personalizado para el Análisis Semántico y la Generación de la RI.
    Dominio: Calificaciones de Estudiantes.
    """
    EXPECTED_HEADER = ["EstudianteID", "Nombre", "Materia", "Calificacion"]

    def __init__(self, header):
        self.header = [h.strip() for h in header] # Limpiar espacios en blanco de la cabecera
        # RI: Estructura de datos para agrupar las notas por estudiante
        # { 101: {"id": 101, "nombre": "Ana", "calificaciones": [...]}, ... }
        self.estudiantes_ri = {} 
        
        # Estructuras para el análisis semántico y estadísticas
        self.errores_semanticos = []
        self.calificaciones_validas = [] # Para estadísticas
        self.materias_unicas = set()
        self.lineas_procesadas = 0

    # --- FASE SEMÁNTICA: Validación del Vocabulario y Reglas ---

    def enterHeader(self, ctx:CSVParser.HeaderContext):
        """Validación del Vocabulario (cabecera)."""
        if self.header != self.EXPECTED_HEADER:
            error_msg = (
                f"Error de Vocabulario. Cabecera esperada: {self.EXPECTED_HEADER}. "
                f"Cabecera encontrada: {self.header}"
            )
            self.errores_semanticos.append(error_msg)
            print(f"⚠️ {error_msg}")
            # Si la cabecera es incorrecta, el análisis es defectuoso, pero permitimos que continúe
            # para recolectar otros errores.

    def exitRow(self, ctx:CSVParser.RowContext):
        """
        Análisis Semántico por Fila y Acción Semántica (Agrupación de RI).
        """
        # Se ignora la cabecera
        if ctx.parentCtx.getRuleIndex() == CSVParser.RULE_header:
            return

        self.lineas_procesadas += 1
        current_fields = [field.getText().strip().replace('"', '') for field in ctx.field()]
        
        # Si la cabecera tiene la longitud correcta, se crea el diccionario. 
        if len(current_fields) != len(self.header):
             self.errores_semanticos.append(f"Línea {ctx.start.line}: Número de campos incorrecto ({len(current_fields)}), esperado ({len(self.header)}).")
             return

        try:
            row_dict = dict(zip(self.header, current_fields))
            
            # Regla Semántica 1: EstudianteID debe ser un entero
            estudiante_id = int(row_dict.get("EstudianteID"))
            
            # Regla Semántica 2: Calificacion debe ser un entero entre 0 y 100
            calificacion = int(row_dict.get("Calificacion"))
            if not (0 <= calificacion <= 100):
                self.errores_semanticos.append(f"Línea {ctx.start.line}: Calificación '{row_dict.get('Calificacion')}' fuera del rango [0, 100].")
                return # Detener el procesamiento de esta fila inválida

            # Acción Semántica: Agrupar datos para la RI
            nombre = row_dict.get("Nombre")
            materia = row_dict.get("Materia")

            if estudiante_id not in self.estudiantes_ri:
                self.estudiantes_ri[estudiante_id] = {
                    "id": estudiante_id,
                    "nombre": nombre,
                    "calificaciones": []
                }
            
            # Añadir la nueva calificación
            self.estudiantes_ri[estudiante_id]["calificaciones"].append({
                "materia": materia,
                "nota": calificacion
            })
            
            # Recolección de datos para estadísticas (solo filas válidas)
            self.calificaciones_validas.append(calificacion)
            self.materias_unicas.add(materia)

        except ValueError as e:
            # Captura errores si EstudianteID o Calificacion no son enteros
            self.errores_semanticos.append(f"Línea {ctx.start.line}: Error de tipo en campo numérico: {e}.")
        except Exception as e:
            # Otros errores inesperados
            self.errores_semanticos.append(f"Línea {ctx.start.line}: Error inesperado: {e}.")

    # --- FASE DE GENERACIÓN DE CÓDIGO INTERMEDIO (RI) ---

    def generar_ri_json(self):
        """Genera la Representación Intermedia (RI) a partir de los datos agrupados."""
        # Se convierte el diccionario de estudiantes (con IDs como claves) a una lista de objetos
        return list(self.estudiantes_ri.values())
    
    # --- FASE DE ESTADÍSTICAS RELEVANTES ---
    
    def generar_estadisticas(self):
        """Calcula las 5 estadísticas relevantes del dominio."""
        stats = {}
        
        num_calificaciones = len(self.calificaciones_validas)
        stats['Total_Registros_Procesados'] = self.lineas_procesadas
        stats['Estudiantes_Unicos'] = len(self.estudiantes_ri)
        stats['Materias_Unicas'] = len(self.materias_unicas)

        if num_calificaciones > 0:
            # 1. Promedio General de Notas
            stats['Promedio_General_Notas'] = round(sum(self.calificaciones_validas) / num_calificaciones, 2)
            
            # 2. Nota Más Alta y Más Baja
            stats['Nota_Maxima'] = max(self.calificaciones_validas)
            stats['Nota_Minima'] = min(self.calificaciones_validas)
            
            # 3. Distribución de notas (Aprobados/Reprobados asumiendo 70)
            aprobados = sum(1 for nota in self.calificaciones_validas if nota >= 70)
            stats['Tasa_Aprobacion'] = f"{round((aprobados / num_calificaciones) * 100, 2)}%"
            
            # 4. Estudiante con el mejor promedio
            mejores_promedios = self._calcular_mejores_promedios()
            stats['Top_Estudiante_Promedio'] = mejores_promedios if mejores_promedios else "N/A"
            
        return stats

    def _calcular_mejores_promedios(self):
        promedios = {}
        for estudiante in self.estudiantes_ri.values():
            notas = [c['nota'] for c in estudiante['calificaciones']]
            if notas:
                promedio = sum(notas) / len(notas)
                promedios[estudiante['nombre']] = round(promedio, 2)
        
        if not promedios:
            return None
        
        # Encontrar el estudiante con el promedio más alto
        mejor_nombre = max(promedios, key=promedios.get)
        mejor_promedio = promedios[mejor_nombre]
        
        # Manejar empates
        empates = [nombre for nombre, prom in promedios.items() if prom == mejor_promedio]
        
        if len(empates) == 1:
            return f"{mejor_nombre} (Promedio: {mejor_promedio})"
        else:
            return f"{', '.join(empates)} (Promedio: {mejor_promedio})"


def main():
    # Cargar el archivo CSV
    try:
        input_stream = FileStream("datos.csv", encoding="utf-8")
    except FileNotFoundError:
        print("❌ Error: No se encontró el archivo 'datos.csv'.")
        return
    
    # --- FASE 1: ANÁLISIS LÉXICO Y SINTÁCTICO ---
    print("\n--- FASE 1: ANÁLISIS LÉXICO Y SINTÁCTICO ---")
    lexer = CSVLexer(input_stream)
    stream = CommonTokenStream(lexer)
    parser = CSVParser(stream)
    
    # Leer la cabecera primero
    header_ctx = parser.header()
    header = [field.getText().strip().replace('"', '') for field in header_ctx.row().field()]
    parser.reset() # Reiniciar el parser para leer el archivo desde el principio
    
    # Iniciar el análisis completo del árbol
    tree = parser.csvFile()
    
    # --- FASE 2: ANÁLISIS SEMÁNTICO (con el Listener) ---
    print("--- FASE 2: ANÁLISIS SEMÁNTICO ---")
    analizador = AnalizadorCalificaciones(header)
    walker = ParseTreeWalker()
    walker.walk(analizador, tree)
    
    # Imprimir errores semánticos
    if analizador.errores_semanticos:
        print("❌ ERRORES SEMÁNTICOS ENCONTRADOS:")
        for error in analizador.errores_semanticos:
            print(f"   - {error}")
    else:
        print("✔️ Análisis Semántico sin errores de validación de reglas.")
        
    # Imprimir Estadísticas
    print("\n--- ESTADÍSTICAS DEL DOMINIO DE CALIFICACIONES ---")
    estadisticas = analizador.generar_estadisticas()
    print(json.dumps(estadisticas, indent=4, ensure_ascii=False))

    # --- FASE 3: GENERACIÓN DE CÓDIGO INTERMEDIO (RI) ---
    print("\n--- FASE 3: GENERACIÓN DE CÓDIGO INTERMEDIO (RI) ---")
    ri_json = analizador.generar_ri_json()
    
    if not ri_json:
        print("❌ No se pudo generar la RI debido a errores de entrada.")
        return

    # Escribir la Representación Intermedia en salida.json
    nombre_archivo_salida = "salida.json"
    with open(nombre_archivo_salida, 'w', encoding='utf-8') as f:
        json.dump(ri_json, f, indent=2, ensure_ascii=False)
        
    print(f"✔️ Representación Intermedia generada con éxito en '{nombre_archivo_salida}'.")
    # Imprimir las primeras filas para verificación visual
    print("\nContenido de salida.json (Primer Estudiante):")
    print(json.dumps(ri_json[0], indent=2, ensure_ascii=False) if ri_json else "[]")

if __name__ == '__main__':
    main()