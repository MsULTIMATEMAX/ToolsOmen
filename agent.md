# agent.md — Instrucciones para agentes que trabajen en ToolsOmen

## Misión

Continuar el desarrollo de ToolsOmen con cambios precisos, conservadores y verificables. El objetivo es mantener la integridad de los archivos `PILL.BIG` de *Blood Omen: Legacy of Kain* para PS1 y PC, así como las funciones de conversión de recursos.

## Lectura obligatoria al iniciar

1. `memoria.md` — punto exacto del proyecto, decisiones y pendientes.
2. Las skills relevantes en `.agents/skills/`.
3. `README.md` — instrucciones y descripción funcional.
4. El código fuente real de los módulos que se vayan a tocar.

No confíes en resúmenes de conversaciones como sustituto del código. La implementación del repositorio es la fuente de verdad para el comportamiento actual; los requisitos explícitos del usuario son la fuente de verdad para el comportamiento deseado.

## Reglas no negociables

## Método de trabajo

### A. Antes de editar

### B. Durante la edición

- Mantener cambios pequeños y localizados.
- Preferir funciones comunes a duplicación de lógica.
- Usar `struct` y endianess explícitos.
- Evitar cargar BIG completos en memoria cuando existe recorrido streaming o `Item` diferido.
- Respetar cancelación y paralelismo existentes.
- No modificar los JSON de datos como efecto secundario de pruebas.

### C. Verificación

Como mínimo:

```bash
python -m compileall -q toolsomen tests
```

Después ejecutar las pruebas específicas afectadas. Para cambios de formato BIG, probar:

Cuando se disponga de PILL.BIG comerciales, ejecutar `tests/test_roundtrip.py` con ambos originales. Si no están disponibles, indicarlo expresamente y usar fixtures sintéticos sin fingir que equivalen a la prueba real.

### D. Entrega

## Criterios para detenerse y preguntar

Solicitar aclaración antes de proceder si una instrucción implica cambiar:

## Skills

