HOW TO RUN

1. Open this folder in VS Code
2. Open Terminal
3. Install packages:
   pip3 install -r requirements.txt

4. Run:
   python3 app.py

5. Open browser:
   http://127.0.0.1:5000

Page flow:
Home Page -> Admin Login / User Login -> Fraud Detection -> ML AI Chatbot -> About Us

Admin Login:
username: admin
password: admin123

Note:
Do not run python -m http.server 8000 for this project.
This is a Flask project, so run python3 app.py only.

UPDATED FLOW
1. First page: http://127.0.0.1:5001/ opens About Us.
2. Home page: http://127.0.0.1:5001/home has one Login button.
3. Login page: choose User Login or Admin Login.
4. Admin login uses default credentials: admin / admin123. Admin signup is disabled.
5. User can create account from User Login page, then check fraud detection.

RUN COMMANDS
pip install -r requirements.txt
python app.py
