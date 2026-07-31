# Usa una imagen base oficial de Python
# Using Python 3.13-slim for latest security patches and better performance
FROM python:3.13-slim

# Establece el directorio de trabajo
WORKDIR /app

# Configura el PYTHONPATH manualmente, sin usar $PYTHONPATH
ENV PYTHONPATH="/app/app"

# Instala Node.js y npm para compilar Tailwind CSS
RUN apt-get update && apt-get install -y \
    curl \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Actualiza pip y configura para resolver dependencias más rápido
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Copia los archivos de requirements y los instala
COPY requirements.txt requirements.txt

# Instalando librería de Google conflictiva aparte
RUN pip install --no-cache-dir "google-cloud-aiplatform[agent_engines,adk]==1.118.0"

# Instala dependencias con opciones optimizadas para resolver conflictos más rápido
RUN pip install --no-cache-dir --use-pep517 -r requirements.txt

# Copia package.json
COPY package.json ./

# Instala dependencias de Node.js (incluyendo devDependencies para el build)
RUN npm install

# Copia el código fuente a la imagen, incluida la carpeta app/
COPY . .

# Compila Tailwind CSS para producción
RUN npm run build:css

# Expone el puerto que usará el contenedor
EXPOSE 8080

# Ejecuta la aplicación con Gunicorn usando gevent workers para concurrencia
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--worker-class", "gevent", "--worker-connections", "1000", "--timeout", "300", "app.main:app"]