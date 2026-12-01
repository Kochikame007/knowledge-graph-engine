

import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable, throwError } from 'rxjs';
export interface Volume { id: string; }
@Injectable({providedIn: 'root'})
export class VolumeService {
  private url = 'http://localhost:8080/volumes';
  constructor(private http: HttpClient) {}
  list(): Observable<Volume[]> {
    return this.http.get<Volume[]>(this.url);
  }
  findVolume(unit: string): Observable<Volume> {
    if (!unit) { return throwError(() => new Error('empty')); }
    return this.http.get<Volume>(`${this.url}/${unit}`);
  }
}
