#!/usr/bin/python3
"""Validate release identity before building or publishing."""
import argparse,re,tomllib
from pathlib import Path

def version(root,tag=None):
 value=tomllib.loads((root/'Cargo.toml').read_text())['package']['version']
 if not re.fullmatch(r'\d+\.\d+\.\d+',value):raise ValueError('Expected a numeric x.y.z package version')
 control=(root/'packaging/debian/control').read_text()
 matches=re.findall(r'^Version:\s*(\S+)\s*$',control,re.M)
 if matches!=[value]:raise ValueError('Cargo and Debian package versions differ')
 if tag is not None and tag!='v'+value:raise ValueError('Tag must be v'+value)
 return value

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--tag');a=p.parse_args()
 try:print(version(a.root,a.tag))
 except (ValueError,KeyError,OSError) as e:p.exit(1,str(e)+'\n')
