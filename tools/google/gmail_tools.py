import os
import base64
from typing import Literal, Optional, List
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pydantic import BaseModel, Field
from .google_apis import create_service
from mcp.server.fastmcp import FastMCP


mcp = FastMCP("Gmail", dependencies =['google-api-python-client', 'google-auth-httplib2', 'google-auth-oauthlib'])

"""
Data Model classes defining relevant fields for the LLM
"""
class EmailMessage(BaseModel):
    msg_id: str = Field(..., description="The ID of the email.")
    subject: str = Field(..., description="The subject of the email.")
    sender: str = Field(..., description="The sender of the email")
    recipients: str = Field(..., description="The recipients of the email.")
    body: str = Field(..., description="The body of the email.")
    snippet: str = Field(..., description="A snippet of the email.")
    has_attachments: bool = Field(..., description="Indicates if the email has attachments.")
    date: str = Field(..., description="The date the email was sent.")
    star: bool = Field(..., description="Indicates if the email was starred")
    label: str = Field(..., description="Labels associated with the email.")

class EmailMessages(BaseModel):
    count: int = Field(..., description="The number of emails.")
    messages: list[EmailMessage] = Field(...,description="A list of emails.")
    next_page_token: str | None = Field(..., description="Token for next page of emails.")

# connects to gmail api server
class GmailTool:
    API_NAME = 'gmail'
    API_VERSION = 'v1'
    SCOPES = ['https://mail.google.com/']  # allows user to create, read, update, delete emails, all scopes here(https://developers.google.com/workspace/gmail/api/auth/scopes)

    def __init__(self, client_secret_file: str) -> None:
        self.client_secret_file = client_secret_file
        self._init_service()
    
    def _init_service(self) -> None:
        self.service = create_service(self.client_secret_file, self.API_NAME, self.API_VERSION, self.SCOPES)
    
    @mcp.tool()
    def send_email(self, to, subject, body, body_type: Literal["html", "plain"] = 'plain', attachment_paths: Optional[List] = None) -> dict:
        """Send an Email using the GMAIL API"""
        try:
            message = MIMEMultipart()
            message['to'] = to
            message['subject'] = subject
            # if message not written in plain text or html it cannot be sent
            if body_type.lower() not in ['plain', 'html']:
                return "ERROR: Body type must be plain or html."
            message.attach(MIMEText(body, body_type.lower()))

            if attachment_paths:
                for att_path in attachment_paths:
                    if os.path_exists(att_path):
                        filename = os.path.basename(att_path)

                        with open(att_path, 'rb') as att:
                            part = MIMEBase("application", "octet-stream")
                            part.set_payload(att.read())
                        encoders.encode_base64(part)

                        part.add_header("Content_Disposition", f"attachment; filename= {filename}")
                        
                        message.attach(part)
                    else:
                        return f'File not found - {att_path}'
            raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode('utf-8')

            response = self.service.users().messages().send(userId='me', body={'raw': raw_message}).execute()

            return {'msg_id': response['id'], 'status': 'success'}
        except Exception as e:
            return {'error': f'An error has occurred: {str(e)}', 'status': 'failed'}
    
    @mcp.tool()   
    def search_emails(self, query=None, label='INBOX', max_results=10, next_page_token=None):
        """Searches for emails in the users inbox"""
        messages = []
        next_page_token_temp = next_page_token
        
        if label == 'ALL':
            label_temp = None
        else:
            label_temp = [label]
        
        # returns up to 500 messages per request
        while True:
            result = self.service.users().messages().list(
                userId='me', q=query, labelIds=label_temp, 
                maxResults = min(500, max_results-len(messages)) if max_results else 500, 
                pageToken = next_page_token_temp).execute()
            messages.extend(result.get('messages', []))
            
            next_page_token_temp = result.get('nextPageToken')
            # if too many items requested we exit the loop
            if not next_page_token_temp or  (max_results and len(messages) >= max_results):
                break
        
        email_messages = []
        for message in messages:
            msg_id = message['id']
            msg_det = self.get_email_message_details(msg_id)
            email_messages.append(msg_det)
        
        email_messages_final = email_messages[:max_results] if max_results else email_messages

        return EmailMessages(
            count = len(email_messages_final),
            messages = email_messages_final,
            next_page_token=next_page_token_temp
        )
    
    @mcp.tool()
    def get_email_message_details(self, msg_id):
        message = self.service.users().messages().get(userId='me', id=msg_id, format='full').execute()
        payload = message['payload']
        headers = payload.get('headers', [])

        # fetch values for the EmailMessage base class
        subject = next((header['value'] for header in headers if header['name'].lower() == 'subject'), None)
        if not subject:
            subject = message.get("subject", "No subject")
        
        sender = next((header['value'] for header in headers if header['name'] == 'From'), 'No sender')
        recipients = next((header['value'] for header in headers if header['name'] == 'To'), 'No recipients')
        snippet = message.get('snippet', 'no snippet')
        has_attachments = any(part.get('filename') for part in payload.get('parts', []) if part.get('filename'))
        date = next((header['value'] for header in headers if header['name'] == 'Date'), 'No date')
        star = message.get('labelIds', []).count('STARRED') > 0
        label = ', '.join(message.get('labelIds', []))

        body = '<not included>'

        return EmailMessage(
            msg_id=msg_id,
            subject=subject,
            sender=sender,
            recipients= recipients,
            body= body,
            snippet=snippet,
            has_attachments=has_attachments,
            date=date,
            star=star,
            label=label
        )
    
    @mcp.tool()
    def get_email_message_body(self, msg_id):
        message = self.service.users().messages().get(userId='me', id=msg_id, format='full').execute()
        payload = message['payload']
        return self.extract_body(payload)

    def extract_body(self, payload):
        """Finds the text body within the email"""
        body = '<Text body not available>'
        if 'parts' in payload:
            for part in payload['parts']:
                if part['mimeType'] == 'multipart/alternative':
                    for subpart in part['parts']:
                        if subpart['mimeType'] == 'text/plain' and 'data' in subpart['body']:
                            body = base64.urlsafe_b64decode(subpart['body']['data']).decode('utf-8')
                            break
                elif part['mimeType'] == 'text/plain' and 'data' in part['body']:
                    body = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8')
                    break
        elif 'body' in payload and 'data' in payload['body']:
            body = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8')
        return body
