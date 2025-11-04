from scripts.logger import get_logger
import logging
log = get_logger('test', level=20)
for h in log.handlers:
	try:
		print('HANDLER', type(h), getattr(h, 'stream', None))
		s = getattr(h, 'stream', None)
		if s is not None:
			print('  stream type:', type(s))
			print('  has encoding:', getattr(s, 'encoding', None))
	except Exception as e:
		print('handler inspect error', e)
log.info('┌─ test ──\n│ line\n└────')
print('done')
