import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import app
class DisconnectTests(unittest.TestCase):
 def handler(self,command,path):
  handler=app.Handler.__new__(app.Handler);handler.command=command;handler.path=path;return handler
 def test_cancelled_media_reads_close_silently(self):
  for path in ['/video-file?id=x','/video-source?id=x&last=1','/video-project-clip?id=x','/video-project-image?id=x','/video-project-export-file?id=x']:
   handler=self.handler('GET',path)
   with patch('builtins.print') as log:
    handler.note_disconnect();log.assert_not_called()
   self.assertTrue(handler.client_disconnected);self.assertTrue(handler.close_connection)
 def test_api_and_post_disconnects_still_report_once(self):
  for method,path in [('POST','/api/video/prompt/create'),('GET','/api/video/job?id=x'),('POST','/video-file')]:
   handler=self.handler(method,path)
   with patch('builtins.print') as log:
    handler.note_disconnect();handler.note_disconnect();self.assertEqual(log.call_count,1)
 def test_other_errors_are_not_classified_as_disconnects(self):
  self.assertFalse(app.is_client_disconnect(OSError('disk failed')))
  self.assertTrue(app.is_client_disconnect(BrokenPipeError()))
