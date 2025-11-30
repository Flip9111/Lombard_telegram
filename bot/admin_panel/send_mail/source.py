import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_email(subject, body):
    receiver_email = "zajavka-tovar@yandex.ru"
    message = MIMEMultipart()
    message["Subject"] = subject
    message["From"] = "ChatGptAkarmain@yandex.ru"
    message["To"] = receiver_email
    message.attach(MIMEText(body, "plain"))
    try:
        server = smtplib.SMTP_SSL("smtp.yandex.ru", 465)
        server.login("ChatGptAkarmain@yandex.ru", "ecpwharuvtofrzpq")
        server.sendmail("ChatGptAkarmain@yandex.ru", receiver_email, message.as_string())
        return True
    except Exception as e:
        return False
    finally:
        if server:
            server.quit()


if __name__ == '__main__':
    print(send_email("Test", "Test email from code"))
