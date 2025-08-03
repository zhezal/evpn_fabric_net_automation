# установка базового образа python минимального размера
FROM python:3.13.3-alpine3.21

# установка рабочей директории в контейнере
WORKDIR /dc_net_automation

# Устанавливаем timezone Europe/Moscow
ENV TZ=Europe/Moscow
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Устанвливаем переменную окружения COLUMNS для того, чтобы сделать вывод в терминал шире
ENV COLUMNS=175

# Устанвливаем переменную окружения для отображения цветов в терминале
ENV TERM=xterm-256color

# копируем настройки pip в наш контейнер, чтобы брать пакеты с локального сервера
COPY pip.conf /etc/pip.conf

#  копируем requirements.txt в контейнер 
COPY requirements.txt .

# установка зависимостей
RUN pip install --no-cache-dir -r requirements.txt

# копирование содержимого локальной директории src в рабочую директорию
COPY . /dc_net_automation

# создаем пустую папку host_vars, в которую скрипт сгенирит переменные хостов
RUN mkdir -p host_vars
