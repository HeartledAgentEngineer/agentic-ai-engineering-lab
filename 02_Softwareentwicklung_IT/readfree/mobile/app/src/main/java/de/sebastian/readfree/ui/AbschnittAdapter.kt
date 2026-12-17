package de.sebastian.readfree.ui

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import de.sebastian.readfree.R
import de.sebastian.readfree.pdf.Textabschnitt

class AbschnittAdapter : RecyclerView.Adapter<AbschnittAdapter.AbschnittViewHolder>() {

    private var abschnitte: List<Textabschnitt> = emptyList()

    fun setzeAbschnitte(neueAbschnitte: List<Textabschnitt>) {
        abschnitte = neueAbschnitte
        notifyDataSetChanged()
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): AbschnittViewHolder {
        val view = LayoutInflater.from(parent.context)
            .inflate(R.layout.item_textabschnitt, parent, false)
        return AbschnittViewHolder(view)
    }

    override fun onBindViewHolder(holder: AbschnittViewHolder, position: Int) {
        val abschnitt = abschnitte[position]
        val zeigeSeite = position == 0 || abschnitte[position - 1].seite != abschnitt.seite
        holder.binde(abschnitt, zeigeSeite)
    }

    override fun getItemCount(): Int = abschnitte.size

    class AbschnittViewHolder(itemView: View) : RecyclerView.ViewHolder(itemView) {
        private val seiteAnsicht: TextView = itemView.findViewById(R.id.abschnitt_seite)
        private val textAnsicht: TextView = itemView.findViewById(R.id.abschnitt_text)

        fun binde(abschnitt: Textabschnitt, zeigeSeite: Boolean) {
            if (zeigeSeite) {
                seiteAnsicht.visibility = View.VISIBLE
                seiteAnsicht.text = itemView.context.getString(R.string.seite_format, abschnitt.seite)
            } else {
                seiteAnsicht.visibility = View.GONE
            }
            textAnsicht.text = abschnitt.text
        }
    }
}
