# Usa una imagen base oficial de Python
# Using Python 3.13-slim for latest security patches and better performance
FROM python:3.13-slim

# Establece el directorio de trabajo
WORKDIR /app

# Configura el PYTHONPATH manualmente, sin usar $PYTHONPATH
ENV PYTHONPATH="/app/app"

# Actualiza pip y configura para resolver dependencias más rápido
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Copia los archivos de requirements y los instala
COPY requirements.txt requirements.txt

# Instalando librería de Google conflictiva aparte
RUN pip install --no-cache-dir "google-cloud-aiplatform[agent_engines,adk]==1.118.0"

# Instala dependencias con opciones optimizadas para resolver conflictos más rápido
RUN pip install --no-cache-dir --use-pep517 -r requirements.txt

# Copia el código fuente a la imagen, incluida la carpeta app/
COPY . .

# Expone el puerto que usará el contenedor
EXPOSE 8080

# Ejecuta la aplicación con Gunicorn
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--timeout", "300", "--workers", "2", "app.main:app"]