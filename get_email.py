from tools.google.gmail_tools import GmailTool

gmail = GmailTool(client_secret_file='client_secret.json')
recent_email = gmail.search_emails(label='INBOX', max_results=1)
if recent_email.messages:
    print(recent_email.messages[0])
else:
    print('No emails found.')
