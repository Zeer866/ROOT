# Root 🌱 v0.2

Lenguaje para crear **sitios web completos** solo con código, fácil de aprender y pensado para escribir desde el celular (Android).
El compilador está escrito en Python (no en JavaScript): lee tus `.root` y genera el sitio.

## Usar en Android (Termux)

```
pkg install python git
python root.py nuevo sitio
python root.py run sitio.root
```

## Comandos

- `python root.py run sitio.root` – compila y abre en `http://localhost:8000`
- `python root.py build sitio.root [-o carpeta]` – genera la carpeta `sitio_web/` con todas las páginas
- `python root.py check sitio.root` – revisa errores
- `python root.py nuevo nombre` – crea un sitio de ejemplo

## Estructura de un archivo .root

Se indenta con 2 espacios. Comentarios con `//`. En el nivel principal solo van:
`pagina`, `componente`, `estilo`, `hacer` y `usar`.

```
usar "lib/barra.root"            // importa otro archivo

estilo boton                     // estilo para TODOS los botones
  degradado morado rosa

componente tarjeta_nombre texto_a   // pieza reutilizable
  tarjeta
    texto texto_a
    contenido                    // aquí va lo que pongas dentro al usarla

pagina "Inicio"                  // primera página = index.html
  ...
pagina "Contacto" en "contacto"  // genera contacto.html
  ...
```

## Opciones de la página
`icono "🌱"` · `descripcion "..."` · `idioma "es"` · `fuente_google "Poppins"`

## Elementos
- Texto: `titulo` `subtitulo` `titulo3` `texto` `codigo` `salto` `linea`
- Enlaces y media: `enlace "texto" "url"` (+ `nuevo` para otra pestaña) · `imagen "foto.png"` · `video "a.mp4"` · `audio "a.mp3"` · `incrustar "url"`
- Estructura: `caja` `fila` `columna` `tarjeta` `seccion` `cabecera` `pie` `menu`
- Listas y tablas: `lista` `numerada` `item` · `tabla` `renglon` `celda` `encabezado`
- Formularios: `formulario "url"` · `entrada "pista"` · `areatexto "pista"` · `seleccion`+`opcion` · `casilla "texto"` · atributos `nombre` `tipo` `valor` `requerido`
- `boton "texto"`

## Estilos
`fondo` `color` `tamano` `ancho` `ancho_max` `alto` `alto_min` `redondo` `espacio` `margen` `separacion` `borde` `fuente` `degradado c1 c2` `opacidad` `alinear izquierda|centro|derecha` `distribuir inicio|centro|fin|entre|alrededor` `fondo_imagen "url"`
Marcas: `negrita` `cursiva` `subrayado` `centrar` `sombra` `margen_auto` `fijo_arriba` `redondo_total` `oculto`
Colores: rojo azul verde amarillo naranja morado rosa negro blanco gris celeste cafe transparente, o `#hex`.

Estilos especiales dentro de cualquier elemento:
```
al_pasar          // cuando pasas el mouse/dedo
  fondo rojo
en_celular        // pantallas pequeñas
  tamano 14
```

## Lógica
`hacer x = valor` · `si cond` / `sino` · `repetir 3 veces [como i]` · `para cada x en lista`
Listas: `["a", "b"]`. Operadores: `+ - * / == != < > <= >= y o no`.

## Interactividad (dentro de `al_tocar`, `al_escribir`, `al_cambiar`)
`avisar "texto"` · `ir "url"` · `cambiar "id" "texto"` · `ocultar "id"` · `aparecer "id"` · `alternar "id"` · `sumar "id" 1` · `fondo_de "id" color` · `color_de "id" color` · `copiar "id_origen" "id_destino"`
El elemento se identifica con `id "nombre"`.

## Publicar en GitHub Pages
1. Sube `sitio.root` (tu sitio principal) y `publicar.yml` copiado a `.github/workflows/`.
2. En el repo: Settings → Pages → Source: **GitHub Actions**.
3. Cada vez que cambies un `.root`, el sitio se compila y se publica solo.

Imágenes y archivos: ponlos en una carpeta `recursos/` y úsalos como `imagen "recursos/foto.png"`.

## Pruebas
```
python -m unittest discover -s tests
```

## Nota
Los navegadores solo entienden HTML/CSS/JS, así que Root *compila* a eso, como otros lenguajes compilan a código máquina. Tú nunca escribes JavaScript.
