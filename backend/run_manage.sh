#!/bin/sh
# Some job runners cannot pass arguments that start with a dash, so jobs get the manage.py arguments in MANAGE_ARGS.
exec python manage.py $MANAGE_ARGS
