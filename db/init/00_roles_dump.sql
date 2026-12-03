-- Solo entorno local: el dump asigna los objetos a "flask_user".
-- LOGIN con la contraseña de desarrollo del panel (flask-lab-api): el módulo Chatbot del panel
-- lee el schema "chatbot" de esta base en local. En producción es la misma base del panel.
CREATE ROLE flask_user LOGIN PASSWORD 'flask_password';
