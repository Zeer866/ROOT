# Root 🌱

Lenguaje para crear páginas web de forma fácil, pensado para usarse desde el celular (Android).
El compilador está escrito en Python (no en JavaScript): lee tu código `.root` y genera la página.

## Usar en Android (Termux)

```
pkg install python git
python root.py nuevo pagina
python root.py run pagina.root
```

## Comandos

- `python root.py run archivo.root` – compila y abre la página en `http://localhost:8000`
- `python root.py build archivo.root` – genera `archivo.html`
- `python root.py check archivo.root` – revisa errores
- `python root.py nuevo nombre` – crea un archivo de ejemplo

## El lenguaje

Todo va dentro de una `pagina`. Se indenta con 2 espacios. Los comentarios empiezan con `//`.

```
pagina "Mi sitio"
  fondo #1a1a2e
  color blanco
  centrar

  hacer nombre = "Zeer"
  titulo "Hola " + nombre

  repetir 3 veces como i
    texto "Número " + i

  si nombre == "Zeer"
    texto "Bienvenido"
  sino
    texto "¿Quién eres?"

  boton "Tócame"
    al_tocar
      mostrar "¡Hola!"
```

**Elementos:** `titulo` `subtitulo` `texto` `boton` `enlace "texto" "url"` `imagen "foto.png"` `entrada "pista"` `caja` `linea`

**Estilos:** `fondo` `color` `tamano` `ancho` `alto` `redondo` `espacio` `margen` `borde` `fuente` y las marcas `negrita` `cursiva` `subrayado` `centrar`.
Colores con nombre: rojo, azul, verde, amarillo, naranja, morado, rosa, negro, blanco, gris, celeste, cafe (o `#hex`).

**Lógica:** `hacer x = valor`, `si` / `sino`, `repetir N veces [como i]`, operadores `+ - * / == != < > <= >=`, `y`, `o`, `no`.

**Eventos** (dentro de `al_tocar`): `mostrar "texto"`, `ir "url"`, `cambiar "id" "texto"` (el elemento usa `id "nombre"`).

## Pruebas

```
python -m unittest discover -s tests
```

## Nota

Los navegadores solo entienden HTML/CSS/JS, así que Root *compila* a eso, igual que otros lenguajes compilan a código máquina. Tú nunca escribes JavaScript.
