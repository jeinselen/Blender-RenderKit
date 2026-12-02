###########################################################################
# Time conversion functions (because datetime doesn't like zero-numbered days or hours over 24)
# •Convert float seconds into string as [hour, minute, second] array (hours expand indefinitely, will not roll over into days)
# •Convert float seconds into string in HH:MM:SS.## format (hours expand indefinitely, will not roll over into days)
# •Convert string in HH:MM:SS.## format into float seconds

def seconds_to_strings(sec):
	# Round to hundredths first so 59.999 carries into the next minute instead of becoming 59.100
	seconds, hundredths = divmod(round(float(sec) * 100), 100)
	minutes, seconds = divmod(seconds, 60)
	hours, minutes = divmod(minutes, 60)
	return [
		"%d" % (hours),
		"%02d" % (minutes),
		"%02d.%02d" % (seconds, hundredths)
	]

def seconds_to_readable(seconds):
	h, m, s = seconds_to_strings(seconds)
	return h + ":" + m + ":" + s

def readable_to_seconds(readable):
	hours, minutes, seconds = readable.split(':')
	return int(hours)*3600 + int(minutes)*60 + float(seconds)
